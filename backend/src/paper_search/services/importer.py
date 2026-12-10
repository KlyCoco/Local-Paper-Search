import hashlib
import json
import logging
import os
import re
import sqlite3
from pathlib import Path, PureWindowsPath

from paper_search.database import Database, Source, Version
from paper_search.errors import ImportFailure, LibraryError
from paper_search.services.extraction import Extracted, Segment, extract_file, read_pdf_metadata
from paper_search.services.folders import EXTENSIONS, list_files, resolve_source
from paper_search.services.structured import Metadata, csv_records, decode_text, is_structured_txt, txt_records

logger = logging.getLogger(__name__)
MAX_DROPPED_BYTES = 64 * 1024 * 1024


def item_result(name: str, row: int | None, status: str, message: str,
                paper_id: int | None = None, version: int | None = None) -> dict:
    return {"source_name": name, "row": row, "status": status,
            "paper_id": paper_id, "version": version, "message": message}


def success(source: Source, result: tuple[str, int, int]) -> dict:
    status, paper_id, version = result
    message = "内容未变化，已跳过" if status == "skipped" else f"已保存 V{version}"
    return item_result(source.name, source.row, status, message, paper_id, version)


def batch_result(items: list[dict]) -> dict:
    counts = dict.fromkeys(("imported", "versioned", "skipped", "failed"), 0)
    for item in items:
        counts[item["status"]] += 1
    return {**counts, "items": items}


def duplicate_result(name: str, duplicate: sqlite3.Row) -> dict:
    return item_result(name, None, "skipped", f"内容与《{duplicate['source_name']}》相同",
                       duplicate["paper_id"], duplicate["version"]) | {"duplicate": True}


def read_source(path: Path, *, digest_only: bool = False) -> bytes:
    with path.open("rb") as stream:
        before = os.fstat(stream.fileno())
        content = hashlib.file_digest(stream, "sha256").digest() if digest_only else stream.read()
        after = path.stat()
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
        after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns,
    ):
        raise ImportFailure("原件在读取时发生变化，请重试")
    return content


def folder_inventory(database: Database, folder_id: int) -> list[dict]:
    root = database.get_folder(folder_id)
    paths = list_files(root)
    records, attempts = database.folder_import_state(folder_id)
    by_path, carriers = {}, {}
    for record in records:
        if record["source_path"]:
            by_path.setdefault(os.path.normcase(str(Path(record["source_path"]))), []).append(record)
        if record["source_row"] is not None:
            carrier_type = record["identity"].split(":", 2)[1]
            carriers.setdefault((carrier_type, record["digest"]), []).append(record)
    by_attempt = {attempt["path_key"]: attempt for attempt in attempts}
    entries = []
    for relative in paths:
        path = root / relative
        current = by_path.get(os.path.normcase(str(path)), [])
        attempt = by_attempt.get(os.path.normcase(str(Path(relative))))
        entry = {"relative_path": relative, "status": "not_imported", "version": None, "last_error": None}
        entries.append(entry)
        if not (current or attempt or (carriers and path.suffix.lower() in {".csv", ".txt"})):
            continue
        try:
            digest = read_source(resolve_source(root, relative), digest_only=True).hex()
        except (OSError, ImportFailure, LibraryError):
            entry.update(status="unavailable", last_error="无法读取当前文件，请刷新重试")
            continue
        active = [record for record in current if record["deleted_at"] is None]
        same = [record for record in active if record["digest"] == digest]
        if path.suffix.lower() in {".csv", ".txt"} and not any(row["source_row"] is None for row in current):
            same = [row for row in carriers.get((path.suffix.lower(), digest), ()) if row["deleted_at"] is None]
        last_items = json.loads(attempt["items"]) if attempt and attempt["digest"] == digest else []
        failed = [item["message"] for item in last_items if item["status"] == "failed"]
        entry["version"] = max((row["version"] for row in same or active), default=None)
        if failed:
            entry["last_error"] = failed[0]
        if same:
            entry["status"] = "imported"
        elif any(row["source_row"] is None and row["deleted_at"] is not None for row in current):
            entry["status"] = "trashed"
        elif failed:
            entry["status"] = "failed"
        elif active:
            entry["status"] = "needs_update"
        elif any(row["digest"] == digest for row in current):
            entry["status"] = "trashed"
        elif any(item.get("duplicate") for item in last_items) and (duplicate := database.duplicate_file(digest)):
            entry.update(status="duplicate", version=duplicate["version"])
    return entries


def parse_managed_file(name: str, content: bytes, text: str | None = None) -> Extracted:
    extension = Path(name).suffix.lower()
    if text is None and extension in {".txt", ".md", ".markdown"}:
        text = decode_text(content)
    return extract_file(content, extension, text)


class Importer:
    def __init__(self, database: Database):
        self.database = database

    def managed(self, folder_id: int, paths: list[str], *, batch: int | None = None,
                skip_duplicates: bool = False) -> list[dict]:
        root = self.database.get_folder(folder_id)
        batch = batch or self.database.start_import(folder_id)
        items = []
        for relative_path in paths:
            name = PureWindowsPath(relative_path).name or relative_path
            path_key = os.path.normcase(str(Path(relative_path)))
            digest = None
            try:
                path = resolve_source(root, relative_path)
                name = path.name
                extension = path.suffix.lower()
                if extension not in EXTENSIONS:
                    raise ImportFailure("不支持此文件格式")
                relative_key = os.path.normcase(str(path.relative_to(root)))
                path_key = relative_key
                identity = f"file:{folder_id}:{relative_key}"
                previous = self.database.current(identity)
                content = read_source(path)
                digest = hashlib.sha256(content).hexdigest()
                source = Source(identity, name, digest, folder_id, path.as_posix())
                results = self._import_content(source, extension, content, previous=previous,
                                               skip_duplicates=skip_duplicates)
            except (ImportFailure, LibraryError) as error:
                results = [item_result(name, None, "failed", str(error))]
            except OSError as error:
                results = [item_result(name, None, "failed", f"读取或转换原件失败（{error}）")]
            except sqlite3.Error:
                logger.exception("Could not save import %s", name)
                results = [item_result(name, None, "failed", "SQLite 写入失败，未保存该版本")]
            results = [item | {"relative_path": relative_path} for item in results]
            self.database.record_import(batch, path_key, digest, results)
            items.extend(results)
        return items

    def dropped(self, folder_id: int, filename: str, content: bytes, batch: int) -> list[dict]:
        name = PureWindowsPath(filename).name
        extension = Path(name).suffix.lower()
        digest = None
        try:
            if extension not in EXTENSIONS or re.search(r'[<>:"/\\|?*\x00-\x1f]', name):
                raise ImportFailure("文件类型或名称无效")
            if len(content) > MAX_DROPPED_BYTES:
                raise ImportFailure("单个文件大小超过 64 MiB")
            digest = hashlib.sha256(content).hexdigest()
            structured = extension == ".csv" or (extension == ".txt" and is_structured_txt(decode_text(content)))
            if not structured and (duplicate := self.database.duplicate_file(digest)):
                results = [duplicate_result(name, duplicate)]
                self.database.record_import(batch, None, digest, results)
                return results
            root = self.database.get_folder(folder_id)
            stem = Path(name).stem.encode("utf-16-le", errors="ignore")[:360].decode("utf-16-le", errors="ignore")
            stem = stem.rstrip(". ") or "文献"
            if PureWindowsPath(name).is_reserved():
                stem = "文献_" + stem
            for attempt in range(1, 1001):
                destination = root / (f"{stem} ({attempt}){extension}" if attempt > 1 else f"{stem}{extension}")
                try:
                    with destination.open("xb") as stream:
                        stream.write(content)
                    break
                except FileExistsError:
                    try:
                        existing = resolve_source(root, destination.name)
                        if existing == destination and read_source(existing, digest_only=True).hex() == digest:
                            break
                    except (OSError, LibraryError, ImportFailure):
                        pass
                    continue
            else:
                raise ImportFailure("目录中没有可用的文件名")
            return self.managed(folder_id, [destination.name], batch=batch, skip_duplicates=True)
        except (ImportFailure, LibraryError, OSError) as error:
            results = [item_result(name or "上传文件", None, "failed", str(error))]
            self.database.record_import(batch, None, digest, results)
            return results

    def upload(self, filename: str, content: bytes) -> list[dict]:
        name = PureWindowsPath(filename).name or "上传文件"
        extension = Path(name).suffix.lower()
        try:
            if extension not in {".csv", ".txt"}:
                raise ImportFailure("上传仅支持结构化 CSV 和模板 TXT，请从绑定目录导入原件")
            source = Source("", name, hashlib.sha256(content).hexdigest())
            return self._import_content(source, extension, content, upload=True)
        except ImportFailure as error:
            return [item_result(name, None, "failed", str(error))]

    def _import_content(self, source: Source, extension: str, content: bytes, *,
                        upload: bool = False, previous: Version | None = None, skip_duplicates: bool = False) -> list[dict]:
        if previous and previous.deleted_at is not None:
            raise ImportFailure("文献已在回收站，请先恢复")
        if previous and previous.digest == source.digest:
            if extension == ".pdf":
                metadata = read_pdf_metadata(content)
                if self.database.backfill_pdf_metadata(source, previous, metadata):
                    result = item_result(source.name, None, "skipped", "已补录 PDF 元数据，原件版本未变化",
                                         previous.paper_id, previous.number)
                    return [result | {"metadata_updated": True}]
            return [success(source, ("skipped", previous.paper_id, previous.number))]
        text = decode_text(content) if extension in {".csv", ".txt", ".md", ".markdown"} else None
        if extension == ".csv" or (previous is None and extension == ".txt" and is_structured_txt(text)):
            return self._import_records(source, extension, text)
        if upload:
            raise ImportFailure("上传的 TXT 须使用字段名=值模板，普通 TXT 请从绑定目录导入")
        if skip_duplicates and not previous and (duplicate := self.database.duplicate_file(source.digest)):
            return [duplicate_result(source.name, duplicate)]
        extracted = parse_managed_file(source.name, content, text)
        result = self.database.save_version(source, Metadata(Path(source.name).stem), extracted, content, previous,
                                            skip_duplicates=skip_duplicates)
        if skip_duplicates and not previous and result[0] == "skipped":
            return [item_result(source.name, None, "skipped", "已有内容相同的文献", result[1], result[2]) | {"duplicate": True}]
        return [success(source, result)]

    def _import_records(self, carrier: Source, extension: str, text: str) -> list[dict]:
        records = csv_records(text) if extension == ".csv" else txt_records(text)
        items = []
        for row, metadata in records:
            if isinstance(metadata, ImportFailure):
                items.append(item_result(carrier.name, row, "failed", str(metadata)))
                continue
            # The carrier can be renamed or moved between upload and managed-folder import.
            identity = f"record:{extension}:{carrier.digest}:{row}"
            source = Source(identity, carrier.name, carrier.digest, carrier.folder_id, carrier.path, row)
            extracted = Extracted([Segment(metadata.record_text(), None, "record", row)])
            try:
                items.append(success(source, self.database.save_version(source, metadata, extracted, None)))
            except ImportFailure as error:
                items.append(item_result(source.name, row, "failed", str(error)))
            except sqlite3.Error:
                logger.exception("Could not save import %s row %d", source.name, row)
                items.append(item_result(source.name, row, "failed", "SQLite 写入失败，未保存该记录"))
        return items
