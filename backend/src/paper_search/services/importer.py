import hashlib
import json
import logging
import os
import re
import sqlite3
from pathlib import Path, PureWindowsPath

from paper_search.database import Database, ManagedRecord, Source, Version
from paper_search.errors import ImportFailure, LibraryError
from paper_search.services.extraction import Extracted, Segment, extract_file, read_pdf_metadata
from paper_search.services.folders import EXTENSIONS, canonical_path_key, list_files, resolve_source
from paper_search.services.structured import Metadata, csv_records, decode_text, is_structured_txt, metadata_digest, txt_records

logger = logging.getLogger(__name__)
MAX_DROPPED_BYTES = 64 * 1024 * 1024


def item_result(name: str, row: int | None, status: str, message: str,
                paper_id: int | None = None, version: int | None = None,
                missing_rows: tuple[int, ...] = (),
                retained_paper_ids: tuple[int, ...] = (),
                in_trash: bool = False,
                trashed_paper_ids: tuple[int, ...] = ()) -> dict:
    payload = {
        "source_name": name, "row": row, "status": status,
        "paper_id": paper_id, "version": version, "message": message,
    }
    if missing_rows:
        payload["missing_rows"] = list(missing_rows)
    if retained_paper_ids:
        payload["retained_paper_ids"] = list(retained_paper_ids)
    if in_trash:
        payload["in_trash"] = True
    if trashed_paper_ids:
        payload["trashed_paper_ids"] = list(trashed_paper_ids)
    return payload


def success(source: Source, result: tuple[str, int, int]) -> dict:
    status, paper_id, version = result
    message = "内容未变化，已跳过" if status == "skipped" else f"已保存 V{version}"
    return item_result(source.name, source.row, status, message, paper_id, version)


def count_items(items: list[dict]) -> dict:
    counts = dict.fromkeys(("imported", "versioned", "skipped", "failed", "retained"), 0)
    for item in items:
        status = item["status"]
        count = len(item.get("retained_paper_ids", ())) if status == "retained" else 1
        counts[status] += count or 1
    return counts


def batch_result(items: list[dict]) -> dict:
    return {**count_items(items), "items": items}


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
    records, attempts = database.folder_import_state(root)
    by_id = {record["paper_id"]: record for record in records}
    by_path, carriers = {}, {}
    for record in records:
        if record["source_path_key"]:
            by_path.setdefault(record["source_path_key"], []).append(record)
        if record["source_row"] is not None:
            carrier_type = record["identity"].split(":", 2)[1]
            carriers.setdefault((carrier_type, record["digest"]), []).append(record)
    by_attempt = {os.path.normcase(str(Path(a["root_path"]) / a["path_key"])): a for a in attempts}
    entries = []
    for relative in paths:
        path = root / relative
        current = by_path.get(os.path.normcase(str(path)), [])
        attempt = by_attempt.get(os.path.normcase(str(path)))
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
        confirmed_rows = [by_id[item["paper_id"]] for item in last_items
                          if item.get("row") and item.get("paper_id") in by_id and item["status"] in {"imported", "skipped"}]
        if confirmed_rows:
            same = [row for row in confirmed_rows if row["deleted_at"] is None]
        failed = [item["message"] for item in last_items if item["status"] == "failed"]
        retained = [item["message"] for item in last_items if item["status"] == "retained"]
        # Older libraries can have imported rows without any attempt history.
        if not last_items and same and same[0]["source_row"] is not None:
            try:
                text = decode_text(read_source(resolve_source(root, relative)))
                rows = csv_records(text) if path.suffix.lower() == ".csv" else txt_records(text)
                failed = [f"第 {number} 条：{value}" for number, value in rows if isinstance(value, ImportFailure)]
            except (OSError, ImportFailure, LibraryError) as error:
                failed = [str(error)]
        entry["version"] = max((row["version"] for row in same or active), default=None)
        if failed:
            entry["last_error"] = failed[0]
        if (failed and (confirmed_rows or (not last_items and same))) or retained:
            entry.update(status="partial", last_error=(failed or retained)[0])
        elif failed:
            entry["status"] = "failed"
        elif confirmed_rows and not same:
            entry["status"] = "trashed"
        elif same:
            entry["status"] = "imported"
        elif any(row["source_row"] is None and row["deleted_at"] is not None for row in current):
            entry["status"] = "trashed"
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


def _record_matches_digest(record: ManagedRecord, incoming_digest: str) -> bool:
    if record.source_row_digest is not None:
        return record.source_row_digest == incoming_digest
    return record.current_metadata_digest == incoming_digest


def _match_existing_row(
    records: list[ManagedRecord],
    incoming_digest: str,
    file_digest: str,
    exact_match: Version | None,
) -> ManagedRecord | None:
    if exact_match is not None:
        for record in records:
            if record.paper_id == exact_match.paper_id:
                return record
    for record in records:
        if record.file_digest == file_digest:
            return record
    if all(_record_matches_digest(record, incoming_digest) for record in records):
        active = [record for record in records if record.deleted_at is None]
        return active[-1] if active else records[-1]
    return None


def _find_relocated_match(
    row: int,
    incoming_digest: str,
    unmatched_existing: dict[int, list[ManagedRecord]],
    all_existing: dict[int, list[ManagedRecord]] | None = None,
) -> tuple[int, ManagedRecord] | None:
    for other_row, records in unmatched_existing.items():
        if other_row == row:
            continue
        for record in records:
            if _record_matches_digest(record, incoming_digest):
                return other_row, record
    if all_existing is not None:
        for other_row, records in all_existing.items():
            if other_row == row:
                continue
            for record in records:
                if _record_matches_digest(record, incoming_digest):
                    return other_row, record
    return None


def _skipped_batch_item(name: str, row: int, paper_id: int, version: int, deleted_at: str | None) -> dict:
    in_trash = deleted_at is not None
    message = "内容未变化，已跳过（该记录当前在回收站）" if in_trash else "内容未变化，已跳过"
    return item_result(name, row, "skipped", message, paper_id, version, in_trash=in_trash)


def _group_row_ranges(rows: list[int]) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    for row in rows:
        if ranges and row == ranges[-1][1] + 1:
            ranges[-1] = (ranges[-1][0], row)
        else:
            ranges.append((row, row))
    return ranges


def _format_row_ranges(rows: list[int]) -> str:
    parts = []
    for start, end in _group_row_ranges(rows):
        if start == end:
            parts.append(f"原第 {start} 条")
        else:
            parts.append(f"原第 {start}～{end} 条")
    return "、".join(parts)


def _retained_missing_rows_item(
    name: str,
    missing_rows: list[int],
    existing_by_row: dict[int, list[ManagedRecord]],
) -> dict:
    records = [record for row in missing_rows for record in existing_by_row[row]]

    paper_ids = tuple(record.paper_id for record in records)
    trashed_ids = tuple(record.paper_id for record in records if record.deleted_at is not None)
    trashed_count = len(trashed_ids)
    rows_label = _format_row_ranges(missing_rows)

    if len(missing_rows) == 1 and len(records) == 1:
        record = records[0]
        is_trashed = record.deleted_at is not None
        trash_note = "，当前在回收站" if is_trashed else ""
        message = f"源文件缺少{rows_label}（文献 #{record.paper_id}{trash_note}），库内记录已保留"
        return item_result(
            name, missing_rows[0], "retained", message,
            paper_id=record.paper_id, version=record.version,
            missing_rows=tuple(missing_rows), retained_paper_ids=paper_ids,
            in_trash=is_trashed, trashed_paper_ids=trashed_ids,
        )

    if len(paper_ids) <= 6:
        ids_label = "、".join(f"#{pid}" for pid in paper_ids)
    else:
        ids_label = "、".join(f"#{pid}" for pid in paper_ids[:6]) + f" 等 {len(paper_ids)} 篇"
    if trashed_count == len(records) and trashed_count > 0:
        trash_note = "，当前均在回收站"
    elif trashed_count > 0:
        trash_note = f"，其中 {trashed_count} 篇当前在回收站"
    else:
        trash_note = ""
    message = (
        f"源文件缺少{rows_label}（共 {len(records)} 条，文献 {ids_label}{trash_note}），"
        "库内记录已保留"
    )
    return item_result(
        name, None, "retained", message,
        paper_id=None, version=None,
        missing_rows=tuple(missing_rows), retained_paper_ids=paper_ids,
        in_trash=(trashed_count == len(records) and trashed_count > 0),
        trashed_paper_ids=trashed_ids,
    )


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
                identity = f"file-path:{canonical_path_key(path)}"
                previous = self.database.current_file(identity, path, folder_id)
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
        created = None
        keep_copy = False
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
                        try:
                            stream.write(content)
                            stream.flush()
                        finally:
                            created = os.fstat(stream.fileno())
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
            # If recording history fails after a version commits, its original must survive.
            keep_copy = True
            results = self.managed(folder_id, [destination.name], batch=batch, skip_duplicates=True)
            keep_copy = any(item["status"] != "failed" for item in results)
            return results
        except (ImportFailure, LibraryError, OSError) as error:
            results = [item_result(name or "上传文件", None, "failed", str(error))]
            self.database.record_import(batch, None, digest, results)
            return results
        finally:
            if created is not None and not keep_copy:
                try:
                    current = destination.lstat()
                    if (os.path.samestat(created, current) and created.st_size == current.st_size
                            and read_source(destination) == content[:current.st_size]):
                        destination.unlink()
                except FileNotFoundError:
                    pass
                except (OSError, ImportFailure):
                    logger.warning("无法清理拖入失败的副本 %s", destination, exc_info=True)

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
        if extension == ".csv" or (previous is None and extension == ".txt" and (
            is_structured_txt(text) or (source.path and self.database.has_managed_rows(source.path))
        )):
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
        item = success(source, result)
        if extracted.page_warnings and result[0] != "skipped":
            item["page_warnings"] = list(extracted.page_warnings)
            item["message"] += "。部分页面未提取正文：" + "；".join(extracted.page_warnings)
        return [item]

    def _import_records(self, carrier: Source, extension: str, text: str) -> list[dict]:
        ext = extension.lower()
        path_key = canonical_path_key(carrier.path) if carrier.path is not None else None
        items = []

        with self.database.connect(write=True) as connection:
            existing_by_row = (
                self.database.managed_batch_records(connection, path_key)
                if path_key is not None
                else {}
            )
            entries = list(csv_records(text, allow_empty=bool(existing_by_row)) if ext == ".csv" else txt_records(text))
            row_digests = {row: metadata_digest(meta) for row, meta in entries if isinstance(meta, Metadata)}

            matched_existing: dict[int, ManagedRecord] = {}
            unmatched_existing: dict[int, list[ManagedRecord]] = {}
            for existing_row, records in existing_by_row.items():
                if existing_row not in row_digests:
                    unmatched_existing[existing_row] = records
                    continue
                exact = self.database.exact_batch_record(connection, ext, carrier.digest, existing_row)
                hit = _match_existing_row(records, row_digests[existing_row], carrier.digest, exact)
                if hit is not None:
                    matched_existing[existing_row] = hit
                else:
                    unmatched_existing[existing_row] = records

            incoming_rows = {row for row, _ in entries}
            relocated_existing_rows: set[int] = set()

            for row, metadata in entries:
                if isinstance(metadata, ImportFailure):
                    items.append(item_result(carrier.name, row, "failed", str(metadata)))
                    continue
                incoming_digest = row_digests[row]

                if not existing_by_row:
                    exact = self.database.exact_batch_record(connection, ext, carrier.digest, row)
                    if exact is not None:
                        if path_key is not None:
                            connection.execute("INSERT OR IGNORE INTO managed_row_aliases VALUES (?, ?)",
                                               (path_key, exact.paper_id))
                        items.append(_skipped_batch_item(carrier.name, row, exact.paper_id, exact.number, exact.deleted_at))
                        continue

                if row in matched_existing:
                    hit = matched_existing[row]
                    if not unmatched_existing:
                        self.database.record_batch_digest(connection, ext, carrier.digest, row, hit.paper_id)
                    items.append(_skipped_batch_item(carrier.name, row, hit.paper_id, hit.version, hit.deleted_at))
                    continue

                if row in unmatched_existing:
                    records = unmatched_existing[row]
                    existing_ids = "、".join(f"#{rec.paper_id}" for rec in records)
                    relocated = _find_relocated_match(row, incoming_digest, unmatched_existing, existing_by_row)
                    if relocated is not None:
                        other_row, other_rec = relocated
                        relocated_existing_rows.add(other_row)
                        message = (
                            f"导入冲突：第 {row} 条记录与原第 {other_row} 条（文献 #{other_rec.paper_id}）内容一致，"
                            f"疑似行顺序变化或增删旧行导致错位（原第 {row} 条为文献 {existing_ids}）；"
                            "已保留已有记录与手工编辑，未覆盖或重复建档"
                        )
                    elif len(records) > 1:
                        message = (
                            f"导入冲突：同一受管文件第 {row} 条存在多条历史记录（文献 {existing_ids}）且内容不一致，"
                            "身份无法确定；已保留已有记录与手工编辑，未覆盖或重复建档"
                        )
                    elif records[0].source_row_digest is None:
                        message = (
                            f"导入冲突：第 {row} 条记录与已有文献 {existing_ids} 内容不一致，"
                            "且该历史记录缺少原始行指纹，无法确认旧行未变或曾被手工编辑；"
                            "已保留已有记录与手工编辑，未覆盖或重复建档"
                        )
                    else:
                        message = (
                            f"导入冲突：同一受管文件第 {row} 条记录内容已变化（已有文献 {existing_ids}），"
                            "为保留已有记录与手工编辑，未覆盖或重复建档"
                        )
                    items.append(item_result(carrier.name, row, "failed", message))
                    continue

                if unmatched_existing:
                    relocated = _find_relocated_match(row, incoming_digest, unmatched_existing)
                    if relocated is not None:
                        other_row, other_rec = relocated
                        relocated_existing_rows.add(other_row)
                        message = (
                            f"导入冲突：第 {row} 条记录与原第 {other_row} 条（文献 #{other_rec.paper_id}）内容一致，"
                            "疑似行顺序变化或中间插入导致旧行后移；已保留已有记录与手工编辑，未重复建档"
                        )
                    else:
                        changed_rows = "、".join(f"第 {r} 条" for r in sorted(unmatched_existing)[:3])
                        suffix = "等" if len(unmatched_existing) > 3 else ""
                        message = (
                            f"导入冲突：同一受管文件已有旧行（{changed_rows}{suffix}）发生变化、缺失或顺序错位，"
                            f"无法可靠确认第 {row} 条是否为新增记录；已保留已有记录与手工编辑，未自动建档"
                        )
                    items.append(item_result(carrier.name, row, "failed", message))
                    continue

                identity = (f"record-managed:{ext}:{path_key}:{row}" if path_key is not None
                            else f"record:{ext}:{carrier.digest}:{row}")
                source = Source(
                    identity, carrier.name, carrier.digest,
                    carrier.folder_id, carrier.path, row, incoming_digest,
                )
                items.append(self._save_batch_row(connection, ext, source, metadata))

            missing_rows = sorted(
                existing_row
                for existing_row in existing_by_row
                if existing_row not in incoming_rows and existing_row not in relocated_existing_rows
            )
            if missing_rows:
                items.append(_retained_missing_rows_item(carrier.name, missing_rows, existing_by_row))
        return items

    def _save_batch_row(
        self,
        connection: sqlite3.Connection,
        extension: str,
        source: Source,
        metadata: Metadata,
    ) -> dict:
        extracted = Extracted([Segment(metadata.record_text(), None, "record", source.row)])
        savepoint = f"batch_row_{source.row}"
        connection.execute(f"SAVEPOINT {savepoint}")
        try:
            result = self.database.store_version(connection, source, metadata, extracted, None, None)
            self.database.record_batch_digest(connection, extension, source.digest, source.row, result[1])
            connection.execute(f"RELEASE SAVEPOINT {savepoint}")
            return success(source, result)
        except ImportFailure as error:
            connection.execute(f"ROLLBACK TO SAVEPOINT {savepoint}")
            connection.execute(f"RELEASE SAVEPOINT {savepoint}")
            return item_result(source.name, source.row, "failed", str(error))
        except sqlite3.Error:
            connection.execute(f"ROLLBACK TO SAVEPOINT {savepoint}")
            connection.execute(f"RELEASE SAVEPOINT {savepoint}")
            logger.exception("Could not save import %s row %d", source.name, source.row)
            return item_result(source.name, source.row, "failed", "SQLite 写入失败，未保存该记录")
