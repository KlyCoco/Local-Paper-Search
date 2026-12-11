"""Cross-check missing bibliography against arXiv, Crossref and OpenAlex."""

import json
import os
import sqlite3
from collections import OrderedDict
from dataclasses import asdict, replace
from datetime import date
from http.client import HTTPException
from pathlib import Path
from threading import Lock
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException

from paper_search.database import Database
from paper_search.errors import ImportFailure, LibraryError
from paper_search.services.arxiv import fetch_arxiv_citation
from paper_search.services.extraction import read_pdf_metadata
from paper_search.services.metadata_enrichment import same_title, title_key, with_arxiv_metadata
from paper_search.services.pdf_metadata import missing_metadata
from paper_search.services.rss import plain_text
from paper_search.services.stats_keywords import effective_keyword_labels
from paper_search.services.structured import FIELDS, Metadata

RESULTS = ("updated", "complete", "not_found", "low_confidence", "network_failed", "parse_failed")
CATALOGS = ("Crossref", "OpenAlex")
ONLINE_FIELDS = {"title", "authors", "year", "abstract"}
PRIORITY = {"not_found": 0, "low_confidence": 1, "network_failed": 2}


def missing_fields(record, manual, sources=None):
    fields = {field for field in FIELDS if field not in manual and missing_metadata(record[field])}
    if "title" not in manual and record["title"] == Path(record["source_name"]).stem:
        fields.add("title")
    if sources and sources.get("keywords", {}).get("kind") == "generated" and "keywords" not in manual:
        if not effective_keyword_labels(record["keywords"] or (), "generated"):
            fields.add("keywords")
    return fields


def merge_missing(local: Metadata, candidate: Metadata, allowed=FIELDS) -> Metadata:
    fields = {field: getattr(candidate, field) for field in FIELDS
              if field in allowed and missing_metadata(getattr(local, field))
              and not missing_metadata(getattr(candidate, field))}
    return replace(local, **fields, sources=local.sources | {
        field: candidate.sources[field] for field in fields if field in candidate.sources
    })


def valid_year(year):
    return year if type(year) is int and 1800 <= year <= date.today().year + 1 else None


def crossref_work(work):
    dates = work.get("published") or work.get("published-print") or work.get("published-online") or {}
    date_parts = (dates.get("date-parts") or [[]])[0]
    return {
        "title": (work.get("title") or [""])[0],
        "authors": tuple(" ".join(filter(None, (item.get("given"), item.get("family"))))
                         for item in work.get("author", ()) if item.get("family")),
        "year": valid_year(date_parts[0]) if date_parts else None,
        "abstract": plain_text(work.get("abstract") or ""),
        "doi": (work.get("DOI") or "").casefold(),
    }


def openalex_work(work):
    inverted = work.get("abstract_inverted_index") or {}
    words = sorted((position, word) for word, positions in inverted.items() for position in positions)
    abstract = " ".join(word for _, word in words) if all(i == p for i, (p, _) in enumerate(words)) else ""
    return {
        "title": work.get("display_name") or work.get("title") or "",
        "authors": tuple(name for item in work.get("authorships", ())
                         if (name := (item.get("author") or {}).get("display_name"))),
        "year": valid_year(work.get("publication_year")), "abstract": abstract,
        "doi": (work.get("doi") or "").casefold().removeprefix("https://doi.org/"),
    }


def catalog_works(provider, doi, title):
    if provider == "Crossref":
        endpoint = "https://api.crossref.org/works"
        url = f"{endpoint}/{quote(doi, safe='/')}" if doi else (
            f"{endpoint}?{urlencode({'query.bibliographic': title, 'rows': 5})}"
        )
        headers = {}
    else:
        endpoint = "https://api.openalex.org/works"
        url = f"{endpoint}/https://doi.org/{quote(doi, safe='/')}" if doi else (
            f"{endpoint}?{urlencode({'search': title, 'per-page': 5})}"
        )
        key = os.environ.get("PAPER_SEARCH_OPENALEX_API_KEY", "").strip()
        headers = {"Authorization": f"Bearer {key}"} if key else {}
    request = Request(url, headers=headers | {"Accept": "application/json", "User-Agent": "Local-Paper-Search/1.0"})
    with urlopen(request, timeout=6) as response:
        body = response.read(2_097_153)
    if len(body) > 2_097_152:
        raise ValueError("Metadata response too large")
    data = json.loads(body)
    if provider == "Crossref":
        message = data["message"]
        return [crossref_work(item) for item in ([message] if doi else message["items"])]
    return [openalex_work(item) for item in ([data] if doi else data["results"])]


def matching_work(works, doi, title, authors, year):
    names = {title_key(name) for name in authors if not missing_metadata(name)}
    matches = []
    for item in works:
        if doi:
            match = item["doi"] == doi and (not title or same_title(title, item["title"])
                                           or title_key(title) == title_key(item["title"]))
        else:
            candidate_names = {title_key(name) for name in item["authors"]}
            match = same_title(title, item["title"]) and (
                bool(names & candidate_names) or (not names and year is not None and year == item["year"])
            ) and (not year or not item["year"] or year == item["year"])
        if match:
            matches.append(item)
    return matches[0] if len(matches) == 1 else None


class MetadataBackfill:
    def __init__(self, database: Database):
        self.database = database
        self.lookup_lock = Lock()
        self.next_lookup = {}
        self.cache = OrderedDict()

    def request(self, provider, key, fetch):
        with self.lookup_lock:
            cache_key = (provider, *key)
            now = monotonic()
            if cache_key in self.cache:
                expiry, response = self.cache.pop(cache_key)
                if now < expiry:
                    self.cache[cache_key] = (expiry, response)
                    return response
            sleep(max(0, self.next_lookup.get(provider, 0) - now))
            self.next_lookup[provider] = monotonic() + (3 if provider == "arXiv" else 1)
            try:
                response = fetch()
            except HTTPError as error:
                error.close()
                if error.code != 404:
                    raise
                response = None
            self.cache[cache_key] = (monotonic() + 3600, response)
            if len(self.cache) > 256:
                self.cache.popitem(last=False)
            return response

    def online(self, parsed, record, missing):
        title = parsed.title or (record["title"] if "title" not in missing else "")
        doi = parsed.doi
        arxiv = None
        reasons = []

        def query(provider, key, fetch):
            try:
                return self.request(provider, key, fetch)
            except HTTPError as error:
                reasons.append(("network_failed", f"{provider} 请求失败（HTTP {error.code}）"))
            except (OSError, HTTPException, ValueError, TypeError, LookupError, ParseError, DefusedXmlException):
                reasons.append(("network_failed", f"无法读取 {provider} 的记录，请检查网络或数据源状态"))
            return None

        if parsed.arxiv_id:
            entry = query("arXiv", (parsed.arxiv_id,), lambda: fetch_arxiv_citation(parsed.arxiv_id))
            if entry and title and same_title(title, entry.title):
                arxiv = asdict(entry) | {"arxiv_doi": entry.arxiv_doi}
                parsed = merge_missing(parsed, with_arxiv_metadata(parsed, arxiv), missing)
                title = parsed.title or title
            elif entry:
                reasons.append(("low_confidence", "arXiv 编号对应记录的标题无法核对"))
            elif not reasons:
                reasons.append(("not_found", "arXiv 未返回对应记录"))

        authors = parsed.authors or record["authors"] or ()
        year = parsed.year or record["year"]
        corroboration = any(not missing_metadata(name) for name in authors) or year
        if not doi and (not title or not corroboration):
            reasons.append(("not_found", "缺少 DOI，且没有可用的标题与作者或年份组合供目录交叉核对"))
        else:
            for provider in CATALOGS:
                if not any(missing_metadata(getattr(parsed, field)) for field in missing & ONLINE_FIELDS):
                    break
                before = len(reasons)
                works = query(provider, (doi or "", title_key(title) if not doi else ""),
                              lambda: catalog_works(provider, doi, title))
                if not works:
                    if len(reasons) == before:
                        reasons.append(("not_found", f"{provider} 未返回候选记录"))
                    continue
                match = matching_work(works, doi, title, authors, year)
                if match is None:
                    reasons.append(("low_confidence", f"{provider} 的候选记录无法唯一核对 DOI 或标题及辅助信息"))
                    continue
                source = {"kind": "external", "detail": f"{provider} {match['doi']}".strip()}
                parsed = merge_missing(parsed, Metadata(**{field: match[field] for field in ONLINE_FIELDS},
                                                        sources={field: source for field in ONLINE_FIELDS}), missing)
                doi = match["doi"] or doi
        return parsed, arxiv, reasons

    def run(self, paper_ids: set[int] | None, use_external: bool) -> dict:
        results = []
        counts = dict.fromkeys(RESULTS, 0)
        for paper_id in self.database.pdf_metadata_candidates(paper_ids):
            title = f"文献 #{paper_id}"
            changed, unresolved, reasons = [], [], []
            try:
                version, snapshot, context = self.database.pdf_metadata_snapshot(paper_id)
                record, manual = context["record"], context["manual"]
                title = record["title"]
                parsed = read_pdf_metadata(snapshot)
                if parsed is None:
                    raise ImportFailure("PDF 快照损坏、加密或无法读取")
                missing = missing_fields(record, manual, context["sources"])
                if context["arxiv"]:
                    parsed = merge_missing(parsed, with_arxiv_metadata(parsed, context["arxiv"]), missing)
                remaining = {field for field in missing & ONLINE_FIELDS if missing_metadata(getattr(parsed, field))}
                arxiv = None
                if use_external and remaining:
                    parsed, arxiv, reasons = self.online(parsed, record, remaining)
                current, locked, changed = self.database.complete_pdf_metadata(version, parsed, arxiv)
                title = current["title"]
                unresolved = [field for field in FIELDS if field in missing_fields(current, locked)]
                if parsed.diagnostic and unresolved:
                    reasons.insert(0, ("not_found", parsed.diagnostic))
                if unresolved:
                    reasons.append(("not_found", "缺少可靠依据，保留待补全字段"))
                status = ("updated" if changed else "complete" if not unresolved
                          else max((state for state, _ in reasons), key=PRIORITY.get))
            except (ImportFailure, LibraryError) as error:
                status, reasons = "parse_failed", [("parse_failed", str(error))]
            except sqlite3.Error:
                status, reasons = "parse_failed", [("parse_failed", "SQLite 读写失败，该文献未完成补全")]
            counts[status] += 1
            reason = "；".join(dict.fromkeys(message for _, message in reasons)) if unresolved or status == "parse_failed" else None
            results.append({"paper_id": paper_id, "title": title, "status": status, "warning": reason,
                            "changes": changed, "missing_fields": unresolved})
        return {"updated": counts["updated"], "unchanged": sum(counts[name] for name in RESULTS[1:-1]),
                "failed": counts["parse_failed"], "counts": counts, "items": results}
