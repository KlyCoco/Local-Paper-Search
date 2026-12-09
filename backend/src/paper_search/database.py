import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from paper_search.errors import ImportFailure, LibraryError
from paper_search.services.extraction import Extracted
from paper_search.services.folders import folder_root
from paper_search.services.structured import FIELDS, Metadata

DEFAULT_DATABASE = Path(__file__).resolve().parents[3] / "data" / "library" / "library.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS folders (
    folder_id INTEGER PRIMARY KEY,
    root_path TEXT NOT NULL,
    path_key TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS papers (
    paper_id INTEGER PRIMARY KEY,
    identity TEXT NOT NULL UNIQUE,
    folder_id INTEGER REFERENCES folders(folder_id),
    source_name TEXT NOT NULL,
    source_path TEXT,
    source_row INTEGER CHECK (source_row >= 1),
    title TEXT NOT NULL,
    authors TEXT NOT NULL,
    year INTEGER,
    keywords TEXT NOT NULL,
    abstract TEXT NOT NULL,
    manual_metadata TEXT NOT NULL DEFAULT '[]',
    deleted_at TEXT
);
CREATE TABLE IF NOT EXISTS versions (
    paper_id INTEGER NOT NULL REFERENCES papers(paper_id),
    version INTEGER NOT NULL CHECK (version >= 1),
    digest TEXT NOT NULL,
    created_at TEXT NOT NULL,
    text_status TEXT NOT NULL CHECK (text_status IN ('ready', 'metadata_only')),
    page_count INTEGER NOT NULL CHECK (page_count >= 0),
    snapshot BLOB,
    preview_pdf BLOB,
    PRIMARY KEY (paper_id, version)
);
CREATE TABLE IF NOT EXISTS text_segments (
    paper_id INTEGER NOT NULL,
    version INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    text TEXT NOT NULL,
    page INTEGER CHECK (page >= 1),
    kind TEXT NOT NULL CHECK (kind IN ('pdf_page', 'slide', 'preview_page', 'record')),
    location_number INTEGER NOT NULL CHECK (location_number >= 1),
    PRIMARY KEY (paper_id, version, ordinal),
    FOREIGN KEY (paper_id, version) REFERENCES versions(paper_id, version),
    CHECK ((kind = 'record' AND page IS NULL)
        OR (kind != 'record' AND page IS NOT NULL AND page = location_number))
);
CREATE TABLE IF NOT EXISTS recommendation_cache (
    cache_id INTEGER PRIMARY KEY CHECK (cache_id = 1),
    updated_at TEXT NOT NULL,
    items TEXT NOT NULL
);
"""

CURRENT_PAPERS = """
SELECT p.*, v.version, v.digest, v.text_status, v.page_count, p.source_row IS NULL AS has_file,
       v.page_count > 0 AND (v.preview_pdf IS NOT NULL OR v.snapshot IS NOT NULL) AS has_preview
FROM papers p JOIN versions v ON v.paper_id = p.paper_id AND v.version = (
    SELECT MAX(version) FROM versions WHERE paper_id = p.paper_id
)
"""
ACTIVE_PAPERS = CURRENT_PAPERS + "WHERE p.deleted_at IS NULL\n"


@dataclass(frozen=True)
class Source:
    identity: str
    name: str
    digest: str
    folder_id: int | None = None
    path: str | None = None
    row: int | None = None


@dataclass(frozen=True)
class Version:
    paper_id: int
    number: int
    digest: str
    deleted_at: str | None = None


class Database:
    def __init__(self, path: Path | None = None):
        self.path = Path(path or os.environ.get("PAPER_SEARCH_DB", DEFAULT_DATABASE)).resolve()

    @contextmanager
    def connect(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=15)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # journal_mode must be set outside a transaction.
        connection = sqlite3.connect(self.path, timeout=15)
        try:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript("BEGIN IMMEDIATE;\n" + SCHEMA)
            columns = {column[1] for column in connection.execute("PRAGMA table_info(papers)")}
            if "deleted_at" not in columns:
                connection.execute("ALTER TABLE papers ADD COLUMN deleted_at TEXT")
            if "manual_metadata" not in columns:
                connection.execute("ALTER TABLE papers ADD COLUMN manual_metadata TEXT NOT NULL DEFAULT '[]'")
            connection.commit()
        finally:
            connection.close()

    def bind_folder(self, path: str | Path) -> dict:
        root = folder_root(path)
        with self.connect(write=True) as connection:
            key = os.path.normcase(str(root))
            connection.execute(
                "INSERT INTO folders (root_path, path_key) VALUES (?, ?) ON CONFLICT(path_key) DO NOTHING",
                (str(root), key),
            )
            bound = connection.execute("SELECT * FROM folders WHERE path_key = ?", (key,)).fetchone()
            return {"folder_id": bound["folder_id"], "display_path": Path(bound["root_path"]).as_posix()}

    def get_folder(self, folder_id: int) -> Path:
        with self.connect() as connection:
            row = connection.execute("SELECT root_path FROM folders WHERE folder_id = ?", (folder_id,)).fetchone()
        if row is None:
            raise LibraryError("folder_not_found", "资料目录未绑定", 404)
        stored = Path(row["root_path"])
        root = folder_root(stored)
        if root != stored:
            raise LibraryError("folder_unavailable", "绑定目录已指向其他位置", 503)
        return root

    @staticmethod
    def _current(connection: sqlite3.Connection, identity: str) -> Version | None:
        row = connection.execute(
            """SELECT p.paper_id, v.version, v.digest, p.deleted_at FROM papers p JOIN versions v USING (paper_id)
               WHERE p.identity = ? ORDER BY v.version DESC LIMIT 1""", (identity,),
        ).fetchone()
        return Version(row["paper_id"], row["version"], row["digest"], row["deleted_at"]) if row else None

    def current(self, identity: str) -> Version | None:
        with self.connect() as connection:
            return self._current(connection, identity)

    def backfill_pdf_metadata(self, source: Source, previous: Version, metadata: Metadata) -> bool:
        with self.connect(write=True) as connection:
            latest = self._current(connection, source.identity)
            if latest is None or latest != previous or latest.deleted_at is not None:
                raise ImportFailure("补录期间文献状态已变化，请刷新后重试")
            return self._fill_pdf_metadata(connection, latest.paper_id, metadata)

    def save_version(
        self, source: Source, metadata: Metadata, extracted: Extracted,
        snapshot: bytes | None, previous: Version | None = None,
    ) -> tuple[str, int, int]:
        with self.connect(write=True) as connection:
            return self.store_version(connection, source, metadata, extracted, snapshot, previous)

    def store_version(
        self, connection: sqlite3.Connection, source: Source, metadata: Metadata, extracted: Extracted,
        snapshot: bytes | None, previous: Version | None,
    ) -> tuple[str, int, int]:
        latest = self._current(connection, source.identity)
        if latest and latest.deleted_at is not None and source.row is None:
            raise ImportFailure("文献已在回收站，请先恢复")
        if latest and latest.digest == source.digest:
            return "skipped", latest.paper_id, latest.number
        if latest != previous:
            raise ImportFailure("导入期间已有其他请求更新了该文献，请重试")
        pdf_metadata = extracted.pdf_metadata
        if latest:
            paper_id = latest.paper_id
            if pdf_metadata is not None:
                self._fill_pdf_metadata(connection, paper_id, pdf_metadata)
        else:
            if pdf_metadata is not None:
                metadata = Metadata(pdf_metadata.title or metadata.title, pdf_metadata.authors,
                                    pdf_metadata.year, pdf_metadata.keywords, pdf_metadata.abstract)
            paper_id = self._insert_paper(connection, source, metadata)
        version = latest.number + 1 if latest else 1
        connection.execute(
            """INSERT INTO versions
               (paper_id, version, digest, created_at, text_status, page_count, snapshot, preview_pdf)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (paper_id, version, source.digest, datetime.now(UTC).isoformat(timespec="milliseconds"),
             "ready" if extracted.segments else "metadata_only", extracted.page_count,
             snapshot, extracted.preview_pdf),
        )
        connection.executemany(
            """INSERT INTO text_segments (paper_id, version, ordinal, text, page, kind, location_number)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            ((paper_id, version, ordinal, segment.text, segment.page, segment.kind, segment.number)
             for ordinal, segment in enumerate(extracted.segments, 1)),
        )
        return ("versioned" if latest else "imported"), paper_id, version

    @staticmethod
    def _insert_paper(connection: sqlite3.Connection, source: Source, metadata: Metadata) -> int:
        cursor = connection.execute(
            """INSERT INTO papers
               (identity, folder_id, source_name, source_path, source_row, title, authors, year, keywords, abstract)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (source.identity, source.folder_id, source.name, source.path, source.row, metadata.title,
             json.dumps(metadata.authors, ensure_ascii=False), metadata.year,
             json.dumps(metadata.keywords, ensure_ascii=False), metadata.abstract),
        )
        return cursor.lastrowid

    @staticmethod
    def _paper_record(row: sqlite3.Row) -> dict:
        paper_id = row["paper_id"]
        return {
            "paper_id": paper_id, "title": row["title"], "authors": json.loads(row["authors"]),
            "year": row["year"], "keywords": json.loads(row["keywords"]), "abstract": row["abstract"],
            "source_name": row["source_name"], "source_path": row["source_path"],
            "version": row["version"], "version_count": row["version"], "page_count": row["page_count"],
            "text_status": row["text_status"],
            "file_url": f"/api/v1/papers/{paper_id}/file" if row["has_file"] else None,
        }

    @staticmethod
    def _write_metadata(connection: sqlite3.Connection, paper_id: int, metadata: Metadata) -> None:
        connection.execute(
            "UPDATE papers SET title = ?, authors = ?, year = ?, keywords = ?, abstract = ? WHERE paper_id = ?",
            (metadata.title, json.dumps(metadata.authors, ensure_ascii=False), metadata.year,
             json.dumps(metadata.keywords, ensure_ascii=False), metadata.abstract, paper_id),
        )

    def _fill_pdf_metadata(self, connection: sqlite3.Connection, paper_id: int, metadata: Metadata) -> bool:
        row = self.current_paper(connection, paper_id)
        record = self._paper_record(row)
        manual = set(json.loads(row["manual_metadata"]))
        # Old file imports used the filename stem as the title. This is the only
        # non-empty value that can be recognized as an import placeholder.
        missing = {field for field in FIELDS if not record[field] or (
            isinstance(record[field], str) and not record[field].strip()
        )}
        if record["title"] == Path(record["source_name"]).stem:
            missing.add("title")
        updates = {field: getattr(metadata, field) for field in missing - manual
                   if getattr(metadata, field) and getattr(metadata, field) != record[field]}
        if not updates:
            return False
        record.update(updates)
        self._write_metadata(connection, paper_id, Metadata(**{field: record[field] for field in FIELDS}))
        return True

    def list_papers(self, page: int, page_size: int) -> dict:
        with self.connect() as connection:
            total = connection.execute("SELECT COUNT(*) FROM papers WHERE deleted_at IS NULL").fetchone()[0]
            rows = connection.execute(
                ACTIVE_PAPERS + "ORDER BY p.paper_id LIMIT ? OFFSET ?", (page_size, (page - 1) * page_size),
            ) if (page - 1) * page_size < total else ()
            return {"items": [self._paper_record(row) for row in rows], "total": total,
                    "page": page, "page_size": page_size}

    @staticmethod
    def _require_paper(connection: sqlite3.Connection, paper_id: int) -> None:
        if not connection.execute(
            "SELECT 1 FROM papers WHERE paper_id = ? AND deleted_at IS NULL", (paper_id,),
        ).fetchone():
            raise LibraryError("paper_not_found", "文献不存在", 404)

    @staticmethod
    def current_paper(connection: sqlite3.Connection, paper_id: int) -> sqlite3.Row:
        row = connection.execute(CURRENT_PAPERS + "WHERE p.paper_id = ?", (paper_id,)).fetchone()
        if row is None:
            raise LibraryError("paper_not_found", "文献不存在", 404)
        return row

    @staticmethod
    def managed_papers(connection: sqlite3.Connection, folder_id: int) -> list[sqlite3.Row]:
        return connection.execute(
            ACTIVE_PAPERS + "AND p.folder_id = ? AND p.source_row IS NULL ORDER BY p.paper_id", (folder_id,),
        ).fetchall()

    @staticmethod
    def set_deleted(connection: sqlite3.Connection, paper_id: int, deleted: bool) -> None:
        timestamp = datetime.now(UTC).isoformat(timespec="milliseconds") if deleted else None
        connection.execute("UPDATE papers SET deleted_at = ? WHERE paper_id = ?", (timestamp, paper_id))

    def list_trash(self, page: int, page_size: int) -> dict:
        with self.connect() as connection:
            total = connection.execute("SELECT COUNT(*) FROM papers WHERE deleted_at IS NOT NULL").fetchone()[0]
            rows = connection.execute(
                "SELECT p.paper_id, p.title, p.deleted_at, MAX(v.version) AS version_count "
                "FROM papers p JOIN versions v USING (paper_id) WHERE p.deleted_at IS NOT NULL "
                "GROUP BY p.paper_id ORDER BY p.deleted_at DESC, p.paper_id DESC LIMIT ? OFFSET ?",
                (page_size, (page - 1) * page_size),
            ) if (page - 1) * page_size < total else ()
            return {"items": [dict(row) for row in rows], "total": total, "page": page, "page_size": page_size}

    def patch_metadata(self, paper_id: int, updates: dict) -> dict:
        with self.connect(write=True) as connection:
            row = self.current_paper(connection, paper_id)
            if row["deleted_at"] is not None:
                raise LibraryError("paper_not_found", "文献不存在", 404)
            record = self._paper_record(row)
            if updates:
                record.update(updates)
                metadata = Metadata(record["title"], record["authors"], record["year"],
                                    record["keywords"], record["abstract"])
                self._write_metadata(connection, paper_id, metadata)
                manual = set(json.loads(row["manual_metadata"])) | updates.keys()
                connection.execute("UPDATE papers SET manual_metadata = ? WHERE paper_id = ?",
                                   (json.dumps(sorted(manual)), paper_id))
                if row["source_row"] is not None:
                    connection.execute(
                        "UPDATE text_segments SET text = ? WHERE paper_id = ? AND version = ? AND kind = 'record'",
                        (metadata.record_text(), paper_id, row["version"]),
                    )
            return record | self._handoff(connection, paper_id, row["version"])

    @staticmethod
    def _segment_record(row: sqlite3.Row) -> dict:
        return {
            "text": row["text"],
            "page": row["page"],
            "location": {"kind": row["kind"], "number": row["location_number"]},
        }

    def _handoff(self, connection: sqlite3.Connection, paper_id: int, version: int) -> dict:
        rows = connection.execute(
            """SELECT text, page, kind, location_number FROM text_segments
               WHERE paper_id = ? AND version = ? ORDER BY ordinal""", (paper_id, version),
        )
        return {
            "paper_id": paper_id, "version": version,
            "text_segments": [self._segment_record(row) for row in rows],
        }

    def search_records(self) -> list[dict]:
        """Return current metadata and text from the same SQLite read snapshot."""
        with self.connect() as connection:
            papers = {
                row["paper_id"]: self._paper_record(row) | {
                    "text_segments": [], "has_preview": bool(row["has_preview"]),
                }
                for row in connection.execute(ACTIVE_PAPERS + "ORDER BY p.paper_id")
            }
            segments = connection.execute(
                f"""WITH current_papers AS ({ACTIVE_PAPERS})
                    SELECT s.paper_id, s.text, s.page, s.kind, s.location_number
                    FROM current_papers p
                    JOIN text_segments s ON s.paper_id = p.paper_id AND s.version = p.version
                    ORDER BY s.paper_id, s.ordinal"""
            )
            for row in segments:
                papers[row["paper_id"]]["text_segments"].append(self._segment_record(row))
            return list(papers.values())

    def active_metadata(self) -> list[Metadata]:
        with self.connect() as connection:
            rows = connection.execute("SELECT title, authors, year, keywords, abstract FROM papers WHERE deleted_at IS NULL")
            return [Metadata(row["title"], tuple(json.loads(row["authors"])), row["year"],
                             tuple(json.loads(row["keywords"])), row["abstract"]) for row in rows]

    @staticmethod
    def recommendation_papers(connection: sqlite3.Connection) -> list[dict]:
        rows = connection.execute(ACTIVE_PAPERS + "ORDER BY p.paper_id")
        return [{"paper_id": row["paper_id"], "title": row["title"], "keywords": json.loads(row["keywords"])}
                for row in rows]

    @staticmethod
    def recommendation_cache(connection: sqlite3.Connection) -> dict:
        row = connection.execute("SELECT updated_at, items FROM recommendation_cache WHERE cache_id = 1").fetchone()
        if row is None:
            return {"updated_at": None, "items": []}
        return {"updated_at": row["updated_at"], "items": json.loads(row["items"])}

    @staticmethod
    def save_recommendations(connection: sqlite3.Connection, updated_at: str, items: list[dict]) -> None:
        connection.execute(
            "INSERT INTO recommendation_cache (cache_id, updated_at, items) VALUES (1, ?, ?) "
            "ON CONFLICT(cache_id) DO UPDATE SET updated_at = excluded.updated_at, items = excluded.items",
            (updated_at, json.dumps(items, ensure_ascii=False)),
        )

    def text_handoff(self, paper_id: int, version: int) -> dict:
        with self.connect() as connection:
            self._require_paper(connection, paper_id)
            self._version(connection, paper_id, version, "version")
            return self._handoff(connection, paper_id, version)

    def detail(self, paper_id: int) -> dict:
        with self.connect() as connection:
            return self.active_detail(connection, paper_id)

    def active_detail(self, connection: sqlite3.Connection, paper_id: int) -> dict:
        row = self.current_paper(connection, paper_id)
        if row["deleted_at"] is not None:
            raise LibraryError("paper_not_found", "文献不存在", 404)
        return self._paper_record(row) | self._handoff(connection, paper_id, row["version"])

    def history(self, paper_id: int) -> dict:
        with self.connect() as connection:
            self._require_paper(connection, paper_id)
            rows = connection.execute(
                """SELECT version, created_at, page_count, snapshot IS NOT NULL AS has_file FROM versions
                   WHERE paper_id = ? ORDER BY version DESC""", (paper_id,),
            )
            return {"items": [
                {"version": row["version"], "created_at": row["created_at"], "is_current": index == 0,
                 "page_count": row["page_count"],
                 "file_url": f"/api/v1/papers/{paper_id}/versions/{row['version']}/file" if row["has_file"] else None}
                for index, row in enumerate(rows)
            ]}

    @staticmethod
    def _version(connection: sqlite3.Connection, paper_id: int, version: int | None, columns: str) -> sqlite3.Row:
        if version is None:
            row = connection.execute(
                f"SELECT {columns} FROM versions WHERE paper_id = ? ORDER BY version DESC LIMIT 1", (paper_id,),
            ).fetchone()
        else:
            row = connection.execute(
                f"SELECT {columns} FROM versions WHERE paper_id = ? AND version = ?", (paper_id, version),
            ).fetchone()
        if row is None:
            raise LibraryError("version_not_found", "文献版本不存在", 404)
        return row

    def snapshot(self, paper_id: int, version: int | None = None) -> tuple[str, bytes]:
        with self.connect() as connection:
            paper = self.current_paper(connection, paper_id)
            if paper["deleted_at"] is not None:
                raise LibraryError("paper_not_found", "文献不存在", 404)
            snapshot = self._version(connection, paper_id, version, "snapshot")["snapshot"]
            if snapshot is None:
                raise LibraryError("file_not_found", "该记录没有独立原件", 404)
            return paper["source_name"], snapshot

    def latest_snapshot(self, connection: sqlite3.Connection, paper_id: int) -> bytes:
        return self._version(connection, paper_id, None, "snapshot")["snapshot"]

    def preview(self, paper_id: int, version: int, page: int) -> bytes:
        with self.connect() as connection:
            self._require_paper(connection, paper_id)
            row = self._version(connection, paper_id, version, "page_count, COALESCE(preview_pdf, snapshot) AS pdf")
            if page > row["page_count"]:
                raise LibraryError("page_out_of_range", "预览页码超出该版本范围")
            return row["pdf"]
