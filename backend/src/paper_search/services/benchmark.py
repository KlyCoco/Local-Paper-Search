"""Compare full ID sets for exact queries on the isolated benchmark corpus."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from .documents import load_samples
from .index import build_prepared_index, prepare_documents
from .search import SearchFilters, candidate_ids
from .terms import TermAnalyzer, normalize_key, normalize_keyword_key

DOCUMENT_COUNT = 10_000
REPETITIONS = 7


@dataclass(frozen=True, slots=True)
class BenchmarkQuery:
    text: str
    filters: SearchFilters = SearchFilters()

    def label(self) -> str:
        if self.filters.author:
            return f"{self.text}（作者={self.filters.author}，{self.filters.year_from}–{self.filters.year_to}）"
        return self.text


QUERIES = (
    BenchmarkQuery("队列"),
    BenchmarkQuery("倒排索引 查询延迟"),
    BenchmarkQuery("关键词共现", SearchFilters(author="江言之", year_from=2024, year_to=2025)),
    BenchmarkQuery("no_unique_term_917284"),
)


@dataclass(frozen=True, slots=True)
class ScanDocument:
    paper_id: int
    terms: frozenset[str]
    authors: frozenset[str]
    keywords: frozenset[str]
    year: int | None


def scan_ids(documents: list[ScanDocument], terms: frozenset[str], filters: SearchFilters) -> set[int]:
    if not terms:
        return set()
    return {
        doc.paper_id for doc in documents
        if terms <= doc.terms
        and (not filters.author or filters.author in doc.authors)
        and (not filters.keyword or filters.keyword in doc.keywords)
        and filters.matches_year(doc.year)
    }


def compare_result(label: str, scanned: set[int], indexed: set[int], scan_ns: float, index_ns: float) -> dict:
    same_ids = scanned == indexed
    return {
        "query": label, "matches": len(scanned), "same_ids": same_ids,
        "scan_ms": scan_ns / 1_000_000, "index_ms": index_ns / 1_000_000,
        "speedup": scan_ns / index_ns if same_ids and index_ns else None,
    }


def _elapsed_ns(operation: Callable[[], set[int]]) -> int:
    start = perf_counter_ns()
    result = operation()
    elapsed = perf_counter_ns() - start
    # Keep allocation and construction inside the timing, teardown outside.
    del result
    return elapsed


def _measure(label: str, scan: Callable[[], set[int]], lookup: Callable[[], set[int]], repetitions: int) -> dict:
    scanned, indexed = scan(), lookup()
    scan_samples, index_samples = [], []
    for run in range(repetitions):
        if run % 2 == 0:
            scan_samples.append(_elapsed_ns(scan))
            index_samples.append(_elapsed_ns(lookup))
        else:
            index_samples.append(_elapsed_ns(lookup))
            scan_samples.append(_elapsed_ns(scan))
    return compare_result(label, scanned, indexed, median(scan_samples), median(index_samples))


def run_benchmark(analyzer: TermAnalyzer, dataset_path: Path, *, repetitions: int | None = None) -> dict:
    repetitions = REPETITIONS if repetitions is None else repetitions
    if repetitions < 1:
        raise ValueError("每组查询的计时次数必须是正整数")
    documents = load_samples(dataset_path)
    if len(documents) < DOCUMENT_COUNT:
        raise ValueError("检索性能实验至少需要 10,000 条文献")
    prepared = list(prepare_documents(documents, analyzer))
    scan_documents = [
        ScanDocument(
            item.document.paper_id, frozenset(token.term for tokens in item.tokens for token in tokens),
            frozenset(normalize_key(value) for value in item.document.authors),
            frozenset(normalize_keyword_key(value) for value in item.document.keywords),
            item.document.year,
        )
        for item in prepared
    ]
    build_start = perf_counter_ns()
    index = build_prepared_index(prepared, analyzer)
    build_ms = (perf_counter_ns() - build_start) / 1_000_000

    items = []
    for query in QUERIES:
        terms = frozenset(analyzer.query_weights(query.text, "exact"))
        items.append(_measure(
            query.label(),
            lambda: scan_ids(scan_documents, terms, query.filters),
            lambda: candidate_ids(index, terms=terms, mode="exact", filters=query.filters),
            repetitions,
        ))
    return {"document_count": len(index.documents), "index_build_ms": build_ms,
            "repetitions": repetitions, "items": items}
