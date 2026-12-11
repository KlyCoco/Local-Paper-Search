import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

from paper_search.errors import ImportFailure, LibraryError
from paper_search.services.extraction import Extracted
from paper_search.services.folders import canonical_path_key, folder_root
from paper_search.services.metadata_enrichment import title_key, with_arxiv_metadata
from paper_search.services.pdf_metadata import HAN_SPACE, missing_metadata
from paper_search.services.stats_keywords import effective_keyword_labels, statistics_keywords
from paper_search.services.structured import FIELDS, Metadata, metadata_digest
from paper_search.services.terms import keyword_labels, normalize_keyword_key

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
    source_path_key TEXT,
    source_row INTEGER CHECK (source_row >= 1),
    source_row_digest TEXT,
    title TEXT NOT NULL,
    authors TEXT NOT NULL,
    year INTEGER,
    keywords TEXT NOT NULL,
    abstract TEXT NOT NULL,
    manual_metadata TEXT NOT NULL DEFAULT '[]',
    metadata_sources TEXT NOT NULL DEFAULT '{}',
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
CREATE TABLE IF NOT EXISTS version_page_warnings (
    paper_id INTEGER NOT NULL,
    version INTEGER NOT NULL,
    warnings TEXT NOT NULL,
    PRIMARY KEY (paper_id, version),
    FOREIGN KEY (paper_id, version) REFERENCES versions(paper_id, version) ON DELETE CASCADE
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
CREATE TABLE IF NOT EXISTS selected_folder (
    selection_id INTEGER PRIMARY KEY CHECK (selection_id = 1),
    folder_id INTEGER NOT NULL REFERENCES folders(folder_id)
);
CREATE TABLE IF NOT EXISTS import_batches (
    batch_id INTEGER PRIMARY KEY,
    folder_id INTEGER REFERENCES folders(folder_id),
    started_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS import_attempts (
    attempt_id INTEGER PRIMARY KEY,
    batch_id INTEGER NOT NULL REFERENCES import_batches(batch_id),
    path_key TEXT,
    digest TEXT,
    items TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS import_attempts_batch ON import_attempts(batch_id);
CREATE INDEX IF NOT EXISTS import_attempts_path ON import_attempts(path_key, attempt_id);
CREATE INDEX IF NOT EXISTS versions_digest ON versions(digest);
CREATE TABLE IF NOT EXISTS batch_digests (
    extension TEXT NOT NULL,
    file_digest TEXT NOT NULL,
    source_row INTEGER NOT NULL CHECK (source_row >= 1),
    paper_id INTEGER NOT NULL REFERENCES papers(paper_id),
    PRIMARY KEY (extension, file_digest, source_row)
);
CREATE TABLE IF NOT EXISTS managed_row_aliases (
    path_key TEXT NOT NULL,
    paper_id INTEGER NOT NULL REFERENCES papers(paper_id),
    PRIMARY KEY (path_key, paper_id)
);
CREATE TABLE IF NOT EXISTS arxiv_downloads (
    digest TEXT PRIMARY KEY,
    metadata TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS discovery_settings (
    settings_id INTEGER PRIMARY KEY CHECK (settings_id = 1),
    settings TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS discovery_favorites (
    url TEXT PRIMARY KEY,
    article TEXT NOT NULL,
    saved_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recommendation_fetch_state (
    state_id INTEGER PRIMARY KEY CHECK (state_id = 1),
    state TEXT NOT NULL
);
"""

SEARCH_INDEX_META_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS search_index_meta (
        meta_id INTEGER PRIMARY KEY CHECK (meta_id = 1),
        instance_id TEXT NOT NULL,
        revision INTEGER NOT NULL DEFAULT 0
    )""",
    """CREATE TRIGGER IF NOT EXISTS trg_search_meta_papers_ins
    AFTER INSERT ON papers
    BEGIN
        UPDATE search_index_meta SET revision = revision + 1 WHERE meta_id = 1;
    END""",
    """CREATE TRIGGER IF NOT EXISTS trg_search_meta_papers_del
    AFTER DELETE ON papers
    BEGIN
        UPDATE search_index_meta SET revision = revision + 1 WHERE meta_id = 1;
    END""",
    """CREATE TRIGGER IF NOT EXISTS trg_search_meta_papers_upd
    AFTER UPDATE OF paper_id, source_name, source_path, source_row, title, authors, year, keywords, abstract, deleted_at ON papers
    WHEN OLD.paper_id IS NOT NEW.paper_id
      OR OLD.source_name IS NOT NEW.source_name
      OR OLD.source_path IS NOT NEW.source_path
      OR OLD.source_row IS NOT NEW.source_row
      OR OLD.title IS NOT NEW.title
      OR OLD.authors IS NOT NEW.authors
      OR OLD.year IS NOT NEW.year
      OR OLD.keywords IS NOT NEW.keywords
      OR OLD.abstract IS NOT NEW.abstract
      OR OLD.deleted_at IS NOT NEW.deleted_at
    BEGIN
        UPDATE search_index_meta SET revision = revision + 1 WHERE meta_id = 1;
    END""",
    """CREATE TRIGGER IF NOT EXISTS trg_search_meta_versions_ins
    AFTER INSERT ON versions
    BEGIN
        UPDATE search_index_meta SET revision = revision + 1 WHERE meta_id = 1;
    END""",
    """CREATE TRIGGER IF NOT EXISTS trg_search_meta_versions_del
    AFTER DELETE ON versions
    BEGIN
        UPDATE search_index_meta SET revision = revision + 1 WHERE meta_id = 1;
    END""",
    """CREATE TRIGGER IF NOT EXISTS trg_search_meta_versions_upd
    AFTER UPDATE OF paper_id, version, text_status, page_count, snapshot, preview_pdf ON versions
    WHEN OLD.paper_id IS NOT NEW.paper_id
      OR OLD.version IS NOT NEW.version
      OR OLD.text_status IS NOT NEW.text_status
      OR OLD.page_count IS NOT NEW.page_count
      OR (OLD.snapshot IS NULL) != (NEW.snapshot IS NULL)
      OR (OLD.preview_pdf IS NULL) != (NEW.preview_pdf IS NULL)
    BEGIN
        UPDATE search_index_meta SET revision = revision + 1 WHERE meta_id = 1;
    END""",
    """CREATE TRIGGER IF NOT EXISTS trg_search_meta_segments_ins
    AFTER INSERT ON text_segments
    BEGIN
        UPDATE search_index_meta SET revision = revision + 1 WHERE meta_id = 1;
    END""",
    """CREATE TRIGGER IF NOT EXISTS trg_search_meta_segments_del
    AFTER DELETE ON text_segments
    BEGIN
        UPDATE search_index_meta SET revision = revision + 1 WHERE meta_id = 1;
    END""",
    """CREATE TRIGGER IF NOT EXISTS trg_search_meta_segments_upd
    AFTER UPDATE OF paper_id, version, text, page, kind, location_number, ordinal ON text_segments
    WHEN OLD.paper_id IS NOT NEW.paper_id
      OR OLD.version IS NOT NEW.version
      OR OLD.text IS NOT NEW.text
      OR OLD.page IS NOT NEW.page
      OR OLD.kind IS NOT NEW.kind
      OR OLD.location_number IS NOT NEW.location_number
      OR OLD.ordinal IS NOT NEW.ordinal
    BEGIN
        UPDATE search_index_meta SET revision = revision + 1 WHERE meta_id = 1;
    END""",
)

KEYWORD_PAGE = """COALESCE((SELECT s.text FROM text_segments s WHERE s.paper_id = p.paper_id
    AND s.version = (SELECT MAX(version) FROM versions WHERE paper_id = p.paper_id)
    AND s.page = 1 ORDER BY s.ordinal LIMIT 1), '')"""

CURRENT_PAPERS = f"""
SELECT p.*, v.version, v.digest, v.text_status, v.page_count, p.source_row IS NULL AS has_file,
       CASE WHEN json_extract(p.metadata_sources, '$.keywords.kind') IS NULL
              OR json_extract(p.metadata_sources, '$.keywords.kind') = 'generated'
            THEN {KEYWORD_PAGE} ELSE '' END AS first_page,
       v.page_count > 0 AND (v.preview_pdf IS NOT NULL OR v.snapshot IS NOT NULL) AS has_preview
FROM papers p JOIN versions v ON v.paper_id = p.paper_id AND v.version = (
    SELECT MAX(version) FROM versions WHERE paper_id = p.paper_id
)
"""
ACTIVE_PAPERS = CURRENT_PAPERS + "WHERE p.deleted_at IS NULL\n"


def paper_file_type(source_name: str) -> str:
    return Path(source_name).suffix[1:].upper() or "未知"


@dataclass(frozen=True)
class Source:
    identity: str
    name: str
    digest: str
    folder_id: int | None = None
    path: str | None = None
    row: int | None = None
    row_digest: str | None = None


@dataclass(frozen=True)
class Version:
    paper_id: int
    number: int
    digest: str
    deleted_at: str | None = None


@dataclass(frozen=True)
class ManagedRecord:
    paper_id: int
    version: int
    file_digest: str
    source_row: int
    source_row_digest: str | None
    current_metadata_digest: str
    deleted_at: str | None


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
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript("BEGIN IMMEDIATE;\n" + SCHEMA)
            columns = {column[1] for column in connection.execute("PRAGMA table_info(papers)")}
            if "deleted_at" not in columns:
                connection.execute("ALTER TABLE papers ADD COLUMN deleted_at TEXT")
            if "manual_metadata" not in columns:
                connection.execute("ALTER TABLE papers ADD COLUMN manual_metadata TEXT NOT NULL DEFAULT '[]'")
            if "metadata_sources" not in columns:
                connection.execute("ALTER TABLE papers ADD COLUMN metadata_sources TEXT NOT NULL DEFAULT '{}'")
            if "source_path_key" not in columns:
                connection.execute("ALTER TABLE papers ADD COLUMN source_path_key TEXT")
            if "source_row_digest" not in columns:
                connection.execute("ALTER TABLE papers ADD COLUMN source_row_digest TEXT")
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_papers_source_path_key ON papers(source_path_key)"
            )
            missing_keys = connection.execute(
                "SELECT paper_id, source_path FROM papers "
                "WHERE source_path IS NOT NULL AND source_path_key IS NULL"
            ).fetchall()
            if missing_keys:
                connection.executemany(
                    "UPDATE papers SET source_path_key = ? WHERE paper_id = ?",
                    ((canonical_path_key(row["source_path"]), row["paper_id"]) for row in missing_keys),
                )
            for statement in SEARCH_INDEX_META_STATEMENTS:
                connection.execute(statement)
            connection.execute(
                "INSERT OR IGNORE INTO search_index_meta (meta_id, instance_id, revision) "
                "VALUES (1, lower(hex(randomblob(16))), 0)"
            )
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
            connection.execute("INSERT INTO selected_folder VALUES (1, ?) ON CONFLICT(selection_id) "
                               "DO UPDATE SET folder_id = excluded.folder_id", (bound["folder_id"],))
            return {"folder_id": bound["folder_id"], "display_path": Path(bound["root_path"]).as_posix()}

    def selected_folder(self) -> dict:
        with self.connect() as connection:
            row = connection.execute("""SELECT folder_id, root_path FROM folders
                                        ORDER BY folder_id = (SELECT folder_id FROM selected_folder) DESC,
                                                 folder_id DESC LIMIT 1""").fetchone()
        return {"folder_id": row["folder_id"], "display_path": Path(row["root_path"]).as_posix()} if row else {}

    def start_import(self, folder_id: int | None = None) -> int:
        with self.connect(write=True) as connection:
            return connection.execute("INSERT INTO import_batches (folder_id, started_at) VALUES (?, ?)",
                                      (folder_id, datetime.now(UTC).isoformat(timespec="milliseconds"))).lastrowid

    def record_import(self, batch_id: int, path_key: str | None, digest: str | None, items: list[dict]) -> None:
        with self.connect(write=True) as connection:
            connection.execute("INSERT INTO import_attempts (batch_id, path_key, digest, items) VALUES (?, ?, ?, ?)",
                               (batch_id, path_key, digest, json.dumps(items, ensure_ascii=False)))

    def import_history(self, folder_id: int | None, page: int, page_size: int) -> dict:
        conditions = "WHERE EXISTS (SELECT 1 FROM import_attempts a WHERE a.batch_id = b.batch_id)"
        args = ()
        if folder_id is not None:
            conditions += " AND b.folder_id = ?"
            args = (folder_id,)
        with self.connect() as connection:
            total = connection.execute("SELECT COUNT(*) FROM import_batches b " + conditions, args).fetchone()[0]
            batches = connection.execute("SELECT * FROM import_batches b " + conditions +
                                         " ORDER BY batch_id DESC LIMIT ? OFFSET ?",
                                         (*args, page_size, (page - 1) * page_size)).fetchall()
            items = []
            for batch in batches:
                attempts = connection.execute("SELECT items FROM import_attempts WHERE batch_id = ? ORDER BY attempt_id",
                                              (batch["batch_id"],))
                items.append(dict(batch) | {"items": [item for attempt in attempts for item in json.loads(attempt[0])]})
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    def folder_import_state(self, root: Path) -> tuple[list, list]:
        prefix = os.path.join(canonical_path_key(root), "")
        with self.connect() as connection:
            papers = connection.execute(
                """SELECT p.paper_id, p.identity, p.source_path_key, p.source_row, p.deleted_at, v.digest, v.version
                   FROM papers p JOIN versions v USING (paper_id)
                   WHERE (p.source_row IS NOT NULL OR substr(p.source_path_key, 1, length(?)) = ?)
                     AND v.version = (SELECT MAX(version) FROM versions WHERE paper_id = p.paper_id)""",
                (prefix, prefix),
            ).fetchall()
            attempts = connection.execute(
                """SELECT f.root_path, a.path_key, a.digest, a.items FROM import_attempts a
                   JOIN import_batches b USING (batch_id) JOIN folders f USING (folder_id)
                   WHERE substr(rtrim(f.path_key, ?) || ? || a.path_key, 1, length(?)) = ?
                     AND attempt_id IN (
                       SELECT MAX(a.attempt_id) FROM import_attempts a JOIN import_batches b USING (batch_id)
                       WHERE a.path_key IS NOT NULL GROUP BY b.folder_id, a.path_key)
                   ORDER BY attempt_id""",
                (os.sep, os.sep, prefix, prefix),
            ).fetchall()
        return papers, attempts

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

    @staticmethod
    def _current_by_id(connection: sqlite3.Connection, paper_id: int) -> Version | None:
        row = connection.execute(
            """SELECT p.paper_id, v.version, v.digest, p.deleted_at FROM papers p JOIN versions v USING (paper_id)
               WHERE p.paper_id = ? ORDER BY v.version DESC LIMIT 1""", (paper_id,),
        ).fetchone()
        return Version(row["paper_id"], row["version"], row["digest"], row["deleted_at"]) if row else None

    @staticmethod
    def _current_for_file(
        connection: sqlite3.Connection,
        identity: str,
        path: str | Path,
        folder_id: int | None = None,
    ) -> Version | None:
        path_key = canonical_path_key(path)
        row = connection.execute(
            """SELECT p.paper_id, v.version, v.digest, p.deleted_at
               FROM papers p JOIN versions v ON v.paper_id = p.paper_id AND v.version = (
                   SELECT MAX(version) FROM versions WHERE paper_id = p.paper_id
               )
               WHERE p.source_row IS NULL
                 AND (p.identity = ? OR p.source_path_key = ?)
               ORDER BY p.deleted_at IS NOT NULL, p.identity = ? DESC, p.folder_id = ? DESC, p.paper_id LIMIT 1""",
            (identity, path_key, identity, folder_id),
        ).fetchone()
        return Version(*row) if row else None

    def current(self, identity: str) -> Version | None:
        with self.connect() as connection:
            return self._current(connection, identity)

    def current_file(self, identity: str, path: str | Path, folder_id: int | None = None) -> Version | None:
        with self.connect() as connection:
            return self._current_for_file(connection, identity, path, folder_id)

    @classmethod
    def exact_batch_record(
        cls, connection: sqlite3.Connection, extension: str, file_digest: str, row: int,
    ) -> Version | None:
        hit = connection.execute(
            """SELECT p.paper_id, v.version, v.digest, p.deleted_at
               FROM batch_digests b
               JOIN papers p ON p.paper_id = b.paper_id
               JOIN versions v ON v.paper_id = p.paper_id AND v.version = (
                   SELECT MAX(version) FROM versions WHERE paper_id = p.paper_id
               )
               WHERE b.extension = ? AND b.file_digest = ? AND b.source_row = ?""",
            (extension.lower(), file_digest, row),
        ).fetchone()
        if hit is not None:
            return Version(hit["paper_id"], hit["version"], hit["digest"], hit["deleted_at"])
        return cls._current(connection, f"record:{extension.lower()}:{file_digest}:{row}")

    @staticmethod
    def record_batch_digest(
        connection: sqlite3.Connection, extension: str, file_digest: str, row: int, paper_id: int,
    ) -> None:
        connection.execute(
            """INSERT OR IGNORE INTO batch_digests (extension, file_digest, source_row, paper_id)
               VALUES (?, ?, ?, ?)""",
            (extension.lower(), file_digest, row, paper_id),
        )

    @staticmethod
    def managed_batch_records(
        connection: sqlite3.Connection, path_key: str,
    ) -> dict[int, list[ManagedRecord]]:
        rows = connection.execute(
            """SELECT p.paper_id,
                      p.source_row, p.source_row_digest, p.title, p.authors, p.year,
                      p.keywords, p.abstract, p.deleted_at, v.version, v.digest
               FROM papers p JOIN versions v ON v.paper_id = p.paper_id AND v.version = (
                   SELECT MAX(version) FROM versions WHERE paper_id = p.paper_id
               )
               WHERE p.source_row IS NOT NULL
                 AND (p.source_path_key = ? OR p.paper_id IN (
                     SELECT paper_id FROM managed_row_aliases WHERE path_key = ?))
               ORDER BY p.source_row, p.paper_id""",
            (path_key, path_key),
        ).fetchall()
        grouped: dict[int, list[ManagedRecord]] = {}
        for row in rows:
            current_meta = Metadata(
                title=row["title"],
                authors=tuple(json.loads(row["authors"])),
                year=row["year"],
                keywords=tuple(json.loads(row["keywords"])),
                abstract=row["abstract"],
            )
            grouped.setdefault(row["source_row"], []).append(
                ManagedRecord(
                    paper_id=row["paper_id"],
                    version=row["version"],
                    file_digest=row["digest"],
                    source_row=row["source_row"],
                    source_row_digest=row["source_row_digest"],
                    current_metadata_digest=metadata_digest(current_meta),
                    deleted_at=row["deleted_at"],
                )
            )
        return grouped

    def has_managed_rows(self, path: str) -> bool:
        key = canonical_path_key(path)
        with self.connect() as connection:
            return bool(connection.execute(
                """SELECT EXISTS (SELECT 1 FROM papers WHERE source_path_key = ? AND source_row IS NOT NULL)
                       OR EXISTS (SELECT 1 FROM managed_row_aliases WHERE path_key = ?)""", (key, key),
            ).fetchone()[0])

    @staticmethod
    def _duplicate_file(connection: sqlite3.Connection, digest: str) -> sqlite3.Row | None:
        return connection.execute(
            """SELECT p.paper_id, p.source_name, v.version FROM versions v JOIN papers p USING (paper_id)
               WHERE v.digest = ? AND p.deleted_at IS NULL AND p.source_row IS NULL
               AND v.version = (SELECT MAX(version) FROM versions WHERE paper_id = p.paper_id)
               ORDER BY p.paper_id LIMIT 1""", (digest,),
        ).fetchone()

    def duplicate_file(self, digest: str) -> sqlite3.Row | None:
        with self.connect() as connection:
            return self._duplicate_file(connection, digest)

    def save_arxiv_download(self, digest: str, metadata: dict) -> None:
        with self.connect(write=True) as connection:
            self._save_arxiv_metadata(connection, digest, metadata)

    def _save_arxiv_metadata(self, connection: sqlite3.Connection, digest: str, metadata: dict) -> None:
        previous = self._arxiv_metadata(connection, digest) or {}
        merged = previous | {key: value for key, value in metadata.items() if value}
        # A successful lookup without a PDF revision must not erase an already known revision.
        if (previous.get("identifier", "").startswith(metadata["identifier"] + "v")
                and previous["identifier"][len(metadata["identifier"]) + 1:].isdigit()):
            merged["identifier"] = previous["identifier"]
        connection.execute(
            "INSERT INTO arxiv_downloads VALUES (?, ?) ON CONFLICT(digest) DO UPDATE SET metadata = excluded.metadata",
            (digest, json.dumps(merged, ensure_ascii=False)),
        )

    @staticmethod
    def _arxiv_metadata(connection: sqlite3.Connection, digest: str) -> dict | None:
        row = connection.execute("SELECT metadata FROM arxiv_downloads WHERE digest = ?", (digest,)).fetchone()
        return json.loads(row[0]) if row else None

    def _pdf_metadata(self, connection: sqlite3.Connection, source: Source, parsed: Metadata | None) -> Metadata | None:
        if Path(source.name).suffix.lower() != ".pdf" or not (arxiv := self._arxiv_metadata(connection, source.digest)):
            return parsed
        return with_arxiv_metadata(parsed, arxiv)

    def backfill_pdf_metadata(self, source: Source, previous: Version, parsed: Metadata | None) -> bool:
        with self.connect(write=True) as connection:
            latest = self._current_by_id(connection, previous.paper_id)
            if latest is None or latest != previous or latest.deleted_at is not None:
                raise ImportFailure("补录期间文献状态已变化，请刷新后重试")
            metadata = self._pdf_metadata(connection, source, parsed)
            return metadata is not None and self._fill_pdf_metadata(connection, latest.paper_id, metadata)

    def pdf_metadata_candidates(self, paper_ids: set[int] | None) -> list[int]:
        with self.connect() as connection:
            rows = connection.execute(ACTIVE_PAPERS + " AND lower(p.source_name) LIKE '%.pdf' AND v.snapshot IS NOT NULL ORDER BY p.paper_id")
            return [row["paper_id"] for row in rows if paper_ids is None or row["paper_id"] in paper_ids]

    def pdf_metadata_snapshot(self, paper_id: int) -> tuple[Version, bytes, dict]:
        with self.connect() as connection:
            row = self.current_paper(connection, paper_id)
            if row["deleted_at"] or not row["source_name"].lower().endswith(".pdf"):
                raise ImportFailure("该记录没有可补全的 PDF 版本")
            version = Version(paper_id, row["version"], row["digest"])
            snapshot = self._version(connection, paper_id, version.number, "snapshot")["snapshot"]
            if snapshot is None:
                raise ImportFailure("没有可读取的 PDF 快照")
            return version, snapshot, {
                "record": self._paper_record(row, raw=True),
                "manual": set(json.loads(row["manual_metadata"])),
                "sources": json.loads(row["metadata_sources"]),
                "arxiv": self._arxiv_metadata(connection, version.digest),
            }

    def complete_pdf_metadata(self, expected: Version, parsed: Metadata, arxiv: dict | None) -> tuple[dict, dict, list]:
        with self.connect(write=True) as connection:
            row = self.current_paper(connection, expected.paper_id)
            if (row["deleted_at"] or row["version"] != expected.number or row["digest"] != expected.digest):
                raise ImportFailure("补全过程中文献版本已变化，请重试")
            if arxiv:
                self._save_arxiv_metadata(connection, expected.digest, arxiv)
            changes = []
            self._fill_pdf_metadata(connection, expected.paper_id, parsed, changes)
            current = self.current_paper(connection, expected.paper_id)
            return (self._paper_record(current, raw=True), json.loads(current["manual_metadata"]), changes)

    def save_version(
        self, source: Source, metadata: Metadata, extracted: Extracted,
        snapshot: bytes | None, previous: Version | None = None, *, skip_duplicates: bool = False,
    ) -> tuple[str, int, int]:
        with self.connect(write=True) as connection:
            return self.store_version(connection, source, metadata, extracted, snapshot, previous,
                                      skip_duplicates=skip_duplicates)

    def store_version(
        self, connection: sqlite3.Connection, source: Source, metadata: Metadata, extracted: Extracted,
        snapshot: bytes | None, previous: Version | None, *, skip_duplicates: bool = False,
    ) -> tuple[str, int, int]:
        if source.row is None and source.path is not None:
            latest = (
                self._current_by_id(connection, previous.paper_id)
                if previous is not None
                else self._current_for_file(connection, source.identity, source.path, source.folder_id)
            )
        else:
            latest = self._current(connection, source.identity)
        if latest and latest.deleted_at is not None and source.row is None:
            raise ImportFailure("文献已在回收站，请先恢复")
        if latest and latest.digest == source.digest:
            return "skipped", latest.paper_id, latest.number
        if latest != previous:
            raise ImportFailure("导入期间已有其他请求更新了该文献，请重试")
        if skip_duplicates and not latest and (duplicate := self._duplicate_file(connection, source.digest)):
            return "skipped", duplicate["paper_id"], duplicate["version"]
        pdf_metadata = self._pdf_metadata(connection, source, extracted.pdf_metadata)
        if latest:
            paper_id = latest.paper_id
            if pdf_metadata is not None:
                self._fill_pdf_metadata(connection, paper_id, pdf_metadata)
        else:
            if pdf_metadata is not None:
                metadata = replace(pdf_metadata, title=pdf_metadata.title or metadata.title)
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
        if extracted.page_warnings:
            connection.execute(
                "INSERT INTO version_page_warnings (paper_id, version, warnings) VALUES (?, ?, ?)",
                (paper_id, version, json.dumps(extracted.page_warnings, ensure_ascii=False)),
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
        path_key = canonical_path_key(source.path) if source.path is not None else None
        provenance = metadata.sources.copy()
        if source.row is not None:
            provenance.update({field: {"kind": "original", "detail": "结构化原件字段"}
                               for field in FIELDS if getattr(metadata, field)})
        elif "title" not in provenance and metadata.title == Path(source.name).stem:
            provenance["title"] = {"kind": "filename", "detail": "原件文件名"}
        cursor = connection.execute(
            """INSERT INTO papers
               (identity, folder_id, source_name, source_path, source_path_key, source_row, source_row_digest,
                title, authors, year, keywords, abstract, metadata_sources)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (source.identity, source.folder_id, source.name, source.path, path_key, source.row, source.row_digest, metadata.title,
             json.dumps(metadata.authors, ensure_ascii=False), metadata.year,
             json.dumps(metadata.keywords, ensure_ascii=False), metadata.abstract, json.dumps(provenance, ensure_ascii=False)),
        )
        return cursor.lastrowid

    @staticmethod
    def _paper_record(row: sqlite3.Row, *, raw: bool = False, normalized_keywords: bool = False) -> dict:
        paper_id = row["paper_id"]
        authors = json.loads(row["authors"])
        keywords = json.loads(row["keywords"])
        if not raw:
            authors = [author for author in (authors or []) if not missing_metadata(author)]
            source = json.loads(row["metadata_sources"]).get("keywords", {}).get("kind", "unknown")
            origin, terms = statistics_keywords(row["keywords"], row["metadata_sources"], row["first_page"])
            # Preserve spelling and ordering in existing original and manually edited lists.
            if normalized_keywords or source == "generated" or origin != source:
                keywords = list(terms.values())
            else:
                keywords = keywords or []
        return {
            "paper_id": paper_id, "title": row["title"], "authors": authors,
            "year": row["year"], "keywords": keywords, "abstract": row["abstract"],
            "source_name": row["source_name"], "source_path": row["source_path"],
            "version": row["version"], "version_count": row["version"], "page_count": row["page_count"],
            "text_status": row["text_status"],
            "file_url": f"/api/v1/papers/{paper_id}/file" if row["has_file"] else None,
        }

    @staticmethod
    def _write_metadata(connection: sqlite3.Connection, row: sqlite3.Row, metadata: Metadata) -> None:
        keywords = json.dumps(metadata.keywords, ensure_ascii=False)
        connection.execute(
            "UPDATE papers SET title = ?, authors = ?, year = ?, keywords = ?, abstract = ?, metadata_sources = ? WHERE paper_id = ?",
            (metadata.title, json.dumps(metadata.authors, ensure_ascii=False), metadata.year, keywords,
             metadata.abstract, json.dumps(metadata.sources, ensure_ascii=False), row["paper_id"]),
        )
        old_kind = json.loads(row["metadata_sources"]).get("keywords", {}).get("kind")
        new_kind = metadata.sources.get("keywords", {}).get("kind")
        # The existing revision trigger already detects keyword value changes.
        if keywords == row["keywords"] and old_kind != new_kind:
            connection.execute("UPDATE search_index_meta SET revision = revision + 1 WHERE meta_id = 1")

    def _fill_pdf_metadata(self, connection: sqlite3.Connection, paper_id: int, metadata: Metadata,
                           changes: list | None = None) -> bool:
        row = self.current_paper(connection, paper_id)
        record = self._paper_record(row, raw=True)
        manual = set(json.loads(row["manual_metadata"]))
        sources = json.loads(row["metadata_sources"])
        updated_sources = sources.copy()
        missing = {field for field in FIELDS if missing_metadata(record[field])}
        if record["title"] == Path(record["source_name"]).stem:
            missing.add("title")
        old_authors = {title_key(author) for author in (record["authors"] or []) if not missing_metadata(author)}
        new_authors = {title_key(author) for author in metadata.authors}
        confirmed = sources.get("authors", {}).get("kind") in {"original", "external", "manual"}
        if (not confirmed and old_authors < new_authors) or (
            old_authors == new_authors
            and any(missing_metadata(author) for author in (record["authors"] or []))
        ):
            missing.add("authors")
        if HAN_SPACE.sub("", record["title"]) == metadata.title:
            missing.add("title")
        if (sources.get("keywords", {}).get("kind") == "generated"
                and metadata.sources.get("keywords", {}).get("kind") == "original"):
            missing.add("keywords")
        changed = False
        for field in FIELDS:
            candidate = getattr(metadata, field)
            if field in manual:
                continue
            evidence = metadata.sources.get(field)
            previous = record[field]
            comparable = tuple(previous or ()) if field in {"authors", "keywords"} else previous
            repair = field in missing and bool(candidate)
            if field == "keywords" and sources.get(field, {}).get("kind") == "generated" and not repair:
                candidate = tuple(effective_keyword_labels(comparable, "generated").values())
                evidence = sources.get(field) if candidate else None
                repair = True
            if repair and candidate != comparable:
                record[field] = candidate
                changed = True
                if evidence:
                    updated_sources[field] = evidence
                else:
                    updated_sources.pop(field, None)
                if changes is not None:
                    changes.append({"field": field, "previous": previous, "value": candidate,
                                    "source": evidence or {"kind": "generated", "detail": "清理缺少可靠边界的自动关键词"}})
            elif candidate == comparable and field not in updated_sources and evidence:
                updated_sources[field] = evidence
        if not changed and sources == updated_sources:
            return False
        self._write_metadata(connection, row, Metadata(**{field: record[field] for field in FIELDS}, sources=updated_sources))
        return True

    def list_papers(self, page: int, page_size: int, query: str = "", kind: str | None = None, *,
                    keyword: str | None = None, author: str | None = None, year: int | None = None,
                    file_type: str | None = None, related_keyword: str | None = None) -> dict:
        condition = ""
        args = []
        if query.strip():
            condition += " AND (instr(lower(p.title), ?) OR instr(lower(p.authors), ?) OR instr(lower(p.source_name), ?))"
            args.extend([query.strip().lower()] * 3)
        if kind:
            condition += " AND p.source_row IS NULL" if kind == "file" else " AND p.source_row IS NOT NULL"
        if author is not None:
            condition += " AND EXISTS (SELECT 1 FROM json_each(p.authors) WHERE value = ?)"
            args.append(author)
        if year is not None:
            condition += " AND p.year = ?"
            args.append(year)
        with self.connect() as connection:
            if keyword is not None or related_keyword is not None:
                def has_keywords(values, sources, page, first, second):
                    terms = statistics_keywords(values, sources, page)[1]
                    return (first is None or first in terms) and (second is None or second in terms)

                connection.create_function("stats_has_keywords", 5, has_keywords, deterministic=True)
                condition += f" AND stats_has_keywords(p.keywords, p.metadata_sources, {KEYWORD_PAGE}, ?, ?)"
                args.extend(normalize_keyword_key(term) if term is not None else None for term in (keyword, related_keyword))
            if file_type is not None:
                connection.create_function("paper_file_type", 1, paper_file_type, deterministic=True)
                condition += " AND paper_file_type(p.source_name) = ?"
                args.append(file_type)
            total = connection.execute("SELECT COUNT(*) FROM papers p WHERE p.deleted_at IS NULL" + condition, args).fetchone()[0]
            rows = connection.execute(
                ACTIVE_PAPERS + condition + " ORDER BY p.paper_id LIMIT ? OFFSET ?", (*args, page_size, (page - 1) * page_size),
            ) if (page - 1) * page_size < total else ()
            return {"items": [self._paper_record(row) | {"has_preview": bool(row["has_preview"])} for row in rows], "total": total,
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
    def managed_papers(connection: sqlite3.Connection, folder_id: int, root: Path) -> list[sqlite3.Row]:
        prefix = os.path.join(canonical_path_key(root), "")
        return connection.execute(
            ACTIVE_PAPERS + """AND p.source_row IS NULL
                AND (p.folder_id = ? OR substr(p.source_path_key, 1, length(?)) = ?) ORDER BY p.paper_id""",
            (folder_id, prefix, prefix),
        ).fetchall()

    @staticmethod
    def has_other_active_file_for_path(
        connection: sqlite3.Connection, paper_id: int, source_path: str | None,
    ) -> bool:
        if source_path is None:
            return False
        target_key = canonical_path_key(source_path)
        rows = connection.execute(
            """SELECT paper_id, source_path, source_path_key FROM papers
               WHERE deleted_at IS NULL AND source_row IS NULL AND paper_id != ? AND source_path IS NOT NULL""",
            (paper_id,),
        ).fetchall()
        for row in rows:
            if row["source_path_key"] == target_key or canonical_path_key(row["source_path"]) == target_key:
                return True
            try:
                if os.path.samefile(row["source_path"], source_path):
                    return True
            except OSError:
                pass
        return False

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
            if updates:
                if "keywords" in updates:
                    updates = {**updates, "keywords": list(keyword_labels(value.strip() for value in updates["keywords"]).values())}
                self._apply_manual_metadata(connection, row, updates)
            return self.active_detail(connection, paper_id)

    def append_keywords(self, paper_id: int, keywords: dict[str, str]) -> bool:
        with self.connect(write=True) as connection:
            row = self.current_paper(connection, paper_id)
            if row["deleted_at"] is not None:
                raise LibraryError("paper_trashed", "文献已在回收站", 409)
            existing = json.loads(row["keywords"]) or []
            if json.loads(row["metadata_sources"]).get("keywords", {}).get("kind") == "generated":
                existing = list(effective_keyword_labels(existing, "generated").values())
            existing_keys = keyword_labels(existing)
            added = [label for key, label in keywords.items() if key not in existing_keys]
            if added:
                self._apply_manual_metadata(connection, row, {"keywords": existing + added})
            return bool(added)

    def _apply_manual_metadata(self, connection: sqlite3.Connection, row: sqlite3.Row, updates: dict) -> None:
        paper_id = row["paper_id"]
        record = self._paper_record(row, raw=True) | updates
        sources = json.loads(row["metadata_sources"])
        sources.update({field: {"kind": "manual", "detail": "人工保存"} for field in updates})
        metadata = Metadata(record["title"], record["authors"], record["year"],
                            record["keywords"], record["abstract"], sources)
        self._write_metadata(connection, row, metadata)
        manual = set(json.loads(row["manual_metadata"])) | updates.keys()
        connection.execute("UPDATE papers SET manual_metadata = ? WHERE paper_id = ?",
                           (json.dumps(sorted(manual)), paper_id))
        if row["source_row"] is not None:
            connection.execute(
                "UPDATE text_segments SET text = ? WHERE paper_id = ? AND version = ? AND kind = 'record'",
                (metadata.record_text(), paper_id, row["version"]),
            )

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

    def _search_records(self, connection: sqlite3.Connection) -> list[dict]:
        papers = {
            row["paper_id"]: self._paper_record(row, normalized_keywords=True) | {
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

    @staticmethod
    def _search_revision(connection: sqlite3.Connection) -> tuple[str, int]:
        row = connection.execute("SELECT instance_id, revision FROM search_index_meta WHERE meta_id = 1").fetchone()
        return row["instance_id"], row["revision"]

    def search_revision(self) -> tuple[str, int]:
        with self.connect() as connection:
            return self._search_revision(connection)

    def search_snapshot(self) -> tuple[tuple[str, int], list[dict]]:
        with self.connect() as connection:
            return self._search_revision(connection), self._search_records(connection)

    def search_records(self) -> list[dict]:
        with self.connect() as connection:
            return self._search_records(connection)

    def stats_documents(self) -> list[dict]:
        """Active papers with the fields used by the collection statistics report."""
        with self.connect() as connection:
            rows = connection.execute(
                f"SELECT p.paper_id, p.title, p.authors, p.year, p.keywords, p.abstract, "
                f"p.source_name, p.metadata_sources, {KEYWORD_PAGE} AS first_page, "
                "(SELECT strftime('%Y', v.created_at) FROM versions v "
                "WHERE v.paper_id = p.paper_id ORDER BY v.version LIMIT 1) AS intake_year "
                "FROM papers p WHERE p.deleted_at IS NULL ORDER BY p.paper_id DESC"
            ).fetchall()
        documents = []
        for row in rows:
            origin, terms = statistics_keywords(row["keywords"], row["metadata_sources"], row["first_page"])
            documents.append({
                "paper_id": row["paper_id"],
                "title": row["title"],
                "authors": [author for author in json.loads(row["authors"]) or []
                            if not missing_metadata(author)],
                "year": row["year"],
                "file_type": paper_file_type(row["source_name"]),
                "intake_year": row["intake_year"],
                "abstract": row["abstract"],
                "keyword_origin": origin,
                "terms": terms,
            })
        return documents

    def stats_metadata(self):
        return [(document["year"], set(document["authors"]), document["file_type"],
                 document["intake_year"], document["keyword_origin"], document["terms"])
                for document in self.stats_documents()]

    def keyword_papers(self):
        """Paper identity plus the keyword terms shared with the statistical analysis."""
        with self.connect() as connection:
            rows = connection.execute(
                f"SELECT p.paper_id, p.title, p.year, p.keywords, p.metadata_sources, {KEYWORD_PAGE} AS first_page "
                "FROM papers p WHERE p.deleted_at IS NULL ORDER BY p.paper_id DESC"
            ).fetchall()
        return [(str(row["paper_id"]), row["title"], row["year"],
                 *statistics_keywords(row["keywords"], row["metadata_sources"], row["first_page"]))
                for row in rows]

    @staticmethod
    def recommendation_papers(connection: sqlite3.Connection) -> list[dict]:
        rows = connection.execute(ACTIVE_PAPERS + "ORDER BY p.paper_id")
        return [{"paper_id": row["paper_id"], "title": row["title"], "abstract": row["abstract"],
                 "keywords": list(statistics_keywords(row["keywords"], row["metadata_sources"], row["first_page"])[1].values())}
                for row in rows]

    @staticmethod
    def discovery_settings(connection: sqlite3.Connection) -> dict:
        row = connection.execute("SELECT settings FROM discovery_settings WHERE settings_id = 1").fetchone()
        return json.loads(row[0]) if row else {"interests": [], "feeds": None}

    def save_discovery_settings(self, settings: dict) -> None:
        with self.connect(write=True) as connection:
            connection.execute("INSERT INTO discovery_settings VALUES (1, ?) "
                               "ON CONFLICT(settings_id) DO UPDATE SET settings = excluded.settings",
                               (json.dumps(settings, ensure_ascii=False),))

    @staticmethod
    def discovery_favorites(connection: sqlite3.Connection) -> list[dict]:
        rows = connection.execute("SELECT article FROM discovery_favorites ORDER BY saved_at DESC, url")
        return [json.loads(row["article"]) for row in rows]

    @staticmethod
    def save_discovery_favorite(connection: sqlite3.Connection, url: str, article: dict | None) -> None:
        if article is None:
            connection.execute("DELETE FROM discovery_favorites WHERE url = ?", (url,))
        else:
            connection.execute("INSERT OR IGNORE INTO discovery_favorites VALUES (?, ?, ?)",
                               (url, json.dumps(article, ensure_ascii=False), datetime.now(UTC).isoformat()))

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

    @staticmethod
    def recommendation_fetch_state(connection: sqlite3.Connection) -> dict | None:
        row = connection.execute("SELECT state FROM recommendation_fetch_state WHERE state_id = 1").fetchone()
        return json.loads(row[0]) if row else None

    @staticmethod
    def save_recommendation_fetch_state(connection: sqlite3.Connection, state: dict) -> None:
        connection.execute(
            "INSERT INTO recommendation_fetch_state (state_id, state) VALUES (1, ?) "
            "ON CONFLICT(state_id) DO UPDATE SET state = excluded.state",
            (json.dumps(state, ensure_ascii=False),),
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
        detail = self._paper_record(row) | self._handoff(connection, paper_id, row["version"])
        sources = json.loads(row["metadata_sources"])
        keyword_origin, _ = statistics_keywords(row["keywords"], row["metadata_sources"], row["first_page"])
        if keyword_origin == "original" and sources.get("keywords", {}).get("kind") != "original":
            sources["keywords"] = {"kind": "original", "detail": "库内首页文本关键词栏"}
        manual = set(json.loads(row["manual_metadata"]))
        for field in FIELDS:
            if field in manual:
                sources[field] = {"kind": "manual", "detail": "人工保存"}
            elif detail[field] and field not in sources:
                sources[field] = {"kind": "legacy", "detail": "早期记录未保存来源"}
        warning_row = connection.execute(
            "SELECT warnings FROM version_page_warnings WHERE paper_id = ? AND version = ?",
            (paper_id, row["version"]),
        ).fetchone()
        detail["page_warnings"] = json.loads(warning_row["warnings"]) if warning_row else []
        detail["metadata_sources"] = sources
        if arxiv := self._arxiv_metadata(connection, row["digest"]):
            detail["arxiv"] = arxiv
        return detail

    def history(self, paper_id: int) -> dict:
        with self.connect() as connection:
            self._require_paper(connection, paper_id)
            rows = connection.execute(
                """SELECT v.version, v.created_at, v.page_count, w.warnings, snapshot IS NOT NULL AS has_file,
                          json_extract(a.metadata, '$.identifier') AS arxiv_id
                   FROM versions v LEFT JOIN arxiv_downloads a ON a.digest = v.digest
                   LEFT JOIN version_page_warnings w ON w.paper_id = v.paper_id AND w.version = v.version
                   WHERE v.paper_id = ? ORDER BY v.version DESC""", (paper_id,),
            )
            return {"items": [
                {"version": row["version"], "created_at": row["created_at"], "is_current": index == 0,
                 "page_count": row["page_count"], "arxiv_id": row["arxiv_id"],
                 "page_warnings": json.loads(row["warnings"]) if row["warnings"] else [],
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
