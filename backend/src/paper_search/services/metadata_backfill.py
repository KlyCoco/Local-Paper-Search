"""Re-read saved PDF snapshots and optionally verify their bibliographic records."""

import sqlite3
from dataclasses import asdict
from http.client import HTTPException
from threading import Lock
from time import monotonic, sleep
from urllib.error import HTTPError
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException

from paper_search.database import Database
from paper_search.errors import ImportFailure, LibraryError
from paper_search.services.arxiv import fetch_arxiv_citation
from paper_search.services.extraction import read_pdf_metadata
from paper_search.services.metadata_enrichment import same_title


class MetadataBackfill:
    def __init__(self, database: Database):
        self.database = database
        self.lookup_lock = Lock()
        self.next_lookup = 0.0

    def lookup(self, identifier: str, title: str) -> tuple[dict | None, str | None]:
        try:
            with self.lookup_lock:
                sleep(max(0, self.next_lookup - monotonic()))
                self.next_lookup = monotonic() + 3
                entry = fetch_arxiv_citation(identifier)
        except HTTPError as error:
            error.close()
            return None, f"arXiv 校验失败（HTTP {error.code}）"
        except (OSError, HTTPException, ValueError, LookupError, ParseError, DefusedXmlException):
            return None, "无法读取 arXiv 元数据，已保留本地提取"
        if not same_title(title, entry.title):
            return None, "原件标题与 arXiv 记录未匹配，已保留本地提取"
        return asdict(entry) | {"arxiv_doi": entry.arxiv_doi}, None

    def run(self, paper_ids: set[int] | None, use_external: bool) -> dict:
        results = []
        counts = dict.fromkeys(("updated", "unchanged", "failed"), 0)
        for paper_id in self.database.pdf_metadata_candidates(paper_ids):
            warning = None
            try:
                version, snapshot, known = self.database.pdf_metadata_snapshot(paper_id)
                parsed = read_pdf_metadata(snapshot)
                if parsed is None:
                    raise ImportFailure("无法提取 PDF 元数据")
                verified = None
                if use_external and parsed.arxiv_id and parsed.title and not (known and known.get("title") and known.get("authors")):
                    verified, warning = self.lookup(parsed.arxiv_id, parsed.title)
                changed = self.database.complete_pdf_metadata(version, parsed, verified)
                status = "updated" if changed else "unchanged"
            except (ImportFailure, LibraryError) as error:
                status, warning = "failed", str(error)
            except sqlite3.Error:
                status, warning = "failed", "SQLite 写入失败，未补全该文献"
            counts[status] += 1
            results.append({"paper_id": paper_id, "status": status, "warning": warning})
        return counts | {"items": results}
