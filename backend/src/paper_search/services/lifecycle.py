import hashlib
import logging
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

from paper_search.database import Database, Source, Version
from paper_search.errors import ImportFailure, LibraryError
from paper_search.services.extraction import Extracted
from paper_search.services.folders import managed_source_exists
from paper_search.services.importer import parse_managed_file, read_source
from paper_search.services.structured import Metadata
from paper_search.services.windows_recycle import recycle_file

logger = logging.getLogger(__name__)


def source_digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def check_original(root: Path, path: Path, digest: str) -> None:
    if not managed_source_exists(root, path):
        raise LibraryError("source_missing", "原件已被移走，请刷新资料目录", 409)
    try:
        actual = source_digest(read_source(path))
    except (ImportFailure, OSError) as error:
        raise LibraryError("source_conflict", "原件无法核对，请刷新资料目录", 409) from error
    if actual != digest:
        raise LibraryError("source_conflict", "原位置有不同内容的文件，请核对原件", 409)


def install_snapshot(root: Path, path: Path, content: bytes) -> None:
    with NamedTemporaryFile(dir=path.parent, prefix=".paper-restore-", suffix=".tmp", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            if managed_source_exists(root, path):
                raise FileExistsError(path)
            if os.name == "nt":
                os.rename(temporary, path)  # Windows rename fails when the destination already exists.
            else:
                os.link(temporary, path)
        finally:
            stream.close()
            temporary.unlink(missing_ok=True)


@dataclass(frozen=True)
class VersionUpdate:
    previous: Version
    source: Source
    content: bytes
    extracted: Extracted


class Lifecycle:
    def __init__(self, database: Database):
        self.database = database

    def delete(self, paper_id: int, expected_version: int | None = None) -> str:
        # A writer transaction keeps import, restore and deletion ordered across workers.
        with self.database.connect(write=True) as connection:
            paper = self.database.current_paper(connection, paper_id)
            if paper["deleted_at"] is not None:
                return "already_trashed"
            if expected_version is not None and expected_version != paper["version"]:
                raise LibraryError("source_conflict", "文献已经切换版本，请刷新后重新确认", 409)
            action = "record_only"
            if paper["source_row"] is None:
                if self.database.has_other_active_file_for_path(connection, paper_id, paper["source_path"]):
                    action = "kept_shared"
                else:
                    root = self.database.get_folder(paper["folder_id"])
                    path = Path(paper["source_path"])
                    check_original(root, path, paper["digest"])
                    recycle_file(path, lambda: check_original(root, path, paper["digest"]))
                    action = "recycled"
            self.database.set_deleted(connection, paper_id, True)
            return action

    def restore(self, paper_id: int) -> dict:
        with self.database.connect(write=True) as connection:
            paper = self.database.current_paper(connection, paper_id)
            if paper["deleted_at"] is not None:
                if paper["source_row"] is None:
                    self._restore_source(connection, paper)
                self.database.set_deleted(connection, paper_id, False)
            return self.database.active_detail(connection, paper_id)

    def _restore_source(self, connection: sqlite3.Connection, paper: sqlite3.Row) -> None:
        root = self.database.get_folder(paper["folder_id"])
        path = Path(paper["source_path"])
        if not managed_source_exists(root, path, make_parents=True):
            try:
                install_snapshot(root, path, self.database.latest_snapshot(connection, paper["paper_id"]))
            except FileExistsError:
                pass  # Check a concurrent claimant against the version digest below.
            except OSError as error:
                raise LibraryError("restore_failed", "无法将原件恢复到原位置", 409) from error
        check_original(root, path, paper["digest"])

    def sync(self, folder_id: int) -> dict:
        root = self.database.get_folder(folder_id)
        with self.database.connect() as connection:
            papers = self.database.managed_papers(connection, folder_id, root)
        missing = []
        updates = []
        failures = []
        paper_roots: dict[int, Path | None] = {folder_id: root}
        for paper in papers:
            paper_folder_id = paper["folder_id"]
            if paper_folder_id not in paper_roots:
                try:
                    paper_roots[paper_folder_id] = self.database.get_folder(paper_folder_id)
                except LibraryError as error:
                    paper_roots[paper_folder_id] = None
                    logger.warning(
                        "绑定目录 #%d 暂不可访问，同步目录 #%d 时跳过其文献并保留旧数据（%s）",
                        paper_folder_id, folder_id, error,
                    )
            scan_root = paper_roots[paper_folder_id]
            if scan_root is None:
                continue
            path = Path(paper["source_path"])
            content = self._scan_source(scan_root, path)
            if content is None:
                missing.append((paper, scan_root))
                continue
            digest = source_digest(content)
            if digest == paper["digest"]:
                continue
            try:
                extracted = parse_managed_file(paper["source_name"], content)
            except (ImportFailure, OSError) as error:
                reason = str(error)
                logger.warning("原件 %s 同步解析失败，保留旧版 V%d（%s）",
                               paper["source_name"], paper["version"], reason)
                failures.append({
                    "paper_id": paper["paper_id"],
                    "version": paper["version"],
                    "source_name": paper["source_name"],
                    "source_path": paper["source_path"],
                    "message": reason,
                })
                continue
            source = Source(
                paper["identity"], paper["source_name"], digest, paper_folder_id, paper["source_path"],
            )
            updates.append((
                VersionUpdate(Version(paper["paper_id"], paper["version"], paper["digest"]),
                              source, content, extracted),
                scan_root,
            ))

        with self.database.connect(write=True) as connection:
            self.database.get_folder(folder_id)
            versioned = trashed = 0
            for paper, scan_root in missing:
                current = self.database.current_paper(connection, paper["paper_id"])
                if current["deleted_at"] is not None or current["version"] != paper["version"]:
                    continue
                if paper["folder_id"] != folder_id:
                    try:
                        scan_root = self.database.get_folder(paper["folder_id"])
                    except LibraryError:
                        continue
                if not self._exists_for_sync(scan_root, Path(paper["source_path"])):
                    self.database.set_deleted(connection, paper["paper_id"], True)
                    trashed += 1
            for update, scan_root in updates:
                if update.source.folder_id != folder_id:
                    try:
                        scan_root = self.database.get_folder(update.source.folder_id)
                    except LibraryError:
                        continue
                latest_content = self._scan_source(scan_root, Path(update.source.path))
                if latest_content is None or source_digest(latest_content) != update.source.digest:
                    continue
                try:
                    status, _, _ = self.database.store_version(
                        connection, update.source,
                        Metadata(Path(update.source.name).stem),
                        update.extracted, update.content, update.previous,
                    )
                except ImportFailure:
                    continue  # A competing version change or recycle operation already won.
                versioned += status == "versioned"
            return {
                "versioned": versioned,
                "trashed": trashed,
                "failed": len(failures),
                "failures": failures,
            }

    @staticmethod
    def _exists_for_sync(root: Path, path: Path) -> bool:
        try:
            return managed_source_exists(root, path)
        except LibraryError as error:
            raise LibraryError("folder_unavailable", f"资料目录扫描失败（{error}）", 503) from error

    @classmethod
    def _scan_source(cls, root: Path, path: Path) -> bytes | None:
        if not cls._exists_for_sync(root, path):
            return None
        try:
            return read_source(path)
        except (ImportFailure, OSError) as error:
            raise LibraryError("folder_unavailable", "资料目录扫描期间无法读取原件，请重试", 503) from error
