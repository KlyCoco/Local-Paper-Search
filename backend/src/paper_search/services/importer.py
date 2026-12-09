import hashlib
import logging
import os
import sqlite3
from pathlib import Path, PureWindowsPath

from paper_search.database import Database, Source, Version
from paper_search.errors import ImportFailure, LibraryError
from paper_search.services.extraction import Extracted, Segment, extract_file, read_pdf_metadata
from paper_search.services.folders import EXTENSIONS, resolve_source
from paper_search.services.structured import Metadata, csv_records, decode_text, is_structured_txt, txt_records

logger = logging.getLogger(__name__)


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


def read_source(path: Path) -> bytes:
    with path.open("rb") as stream:
        before = os.fstat(stream.fileno())
        content = stream.read()
        after = path.stat()
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
        after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns,
    ):
        raise ImportFailure("原件在读取时发生变化，请重试")
    return content


def parse_managed_file(name: str, content: bytes, text: str | None = None) -> Extracted:
    extension = Path(name).suffix.lower()
    if text is None and extension in {".txt", ".md", ".markdown"}:
        text = decode_text(content)
    return extract_file(content, extension, text)


class Importer:
    def __init__(self, database: Database):
        self.database = database

    def managed(self, folder_id: int, paths: list[str]) -> list[dict]:
        root = self.database.get_folder(folder_id)
        items = []
        for relative_path in paths:
            name = PureWindowsPath(relative_path).name or relative_path
            try:
                path = resolve_source(root, relative_path)
                name = path.name
                extension = path.suffix.lower()
                if extension not in EXTENSIONS:
                    raise ImportFailure("不支持此文件格式")
                relative_key = os.path.normcase(str(path.relative_to(root)))
                identity = f"file:{folder_id}:{relative_key}"
                previous = self.database.current(identity)
                content = read_source(path)
                digest = hashlib.sha256(content).hexdigest()
                source = Source(identity, name, digest, folder_id, path.as_posix())
                items.extend(self._import_content(source, extension, content, previous=previous))
            except (ImportFailure, LibraryError) as error:
                items.append(item_result(name, None, "failed", str(error)))
            except OSError as error:
                items.append(item_result(name, None, "failed", f"读取或转换原件失败（{error}）"))
            except sqlite3.Error:
                logger.exception("Could not save import %s", name)
                items.append(item_result(name, None, "failed", "SQLite 写入失败，未保存该版本"))
        return items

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
                        upload: bool = False, previous: Version | None = None) -> list[dict]:
        if previous and previous.deleted_at is not None:
            raise ImportFailure("文献已在回收站，请先恢复")
        if previous and previous.digest == source.digest:
            if extension == ".pdf":
                metadata = read_pdf_metadata(content)
                if metadata and self.database.backfill_pdf_metadata(source, previous, metadata):
                    result = item_result(source.name, None, "skipped", "已补录 PDF 元数据，原件版本未变化",
                                         previous.paper_id, previous.number)
                    return [result | {"metadata_updated": True}]
            return [success(source, ("skipped", previous.paper_id, previous.number))]
        text = decode_text(content) if extension in {".csv", ".txt", ".md", ".markdown"} else None
        if extension == ".csv" or (previous is None and extension == ".txt" and is_structured_txt(text)):
            return self._import_records(source, extension, text)
        if upload:
            raise ImportFailure("上传的 TXT 须使用字段名=值模板，普通 TXT 请从绑定目录导入")
        extracted = parse_managed_file(source.name, content, text)
        result = self.database.save_version(source, Metadata(Path(source.name).stem), extracted, content, previous)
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
