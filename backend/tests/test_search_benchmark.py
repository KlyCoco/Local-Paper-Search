import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from paper_search.api.benchmarks import create_benchmark_router
from paper_search.services import benchmark
from paper_search.services.benchmark import ScanDocument, compare_result, scan_ids
from paper_search.services.search import SearchFilters
from paper_search.services.terms import TermAnalyzer

BACKEND = Path(__file__).resolve().parents[1]


class SearchBenchmarkTests(unittest.TestCase):
    def test_id_set_and_zero_time_control_the_ratio(self):
        self.assertFalse(compare_result("test", {1, 2}, {1, 3}, 100, 20)["same_ids"])
        self.assertIsNone(compare_result("test", {1, 2}, {1, 3}, 100, 20)["speedup"])
        self.assertIsNone(compare_result("test", {1}, {1}, 100, 0)["speedup"])
        self.assertEqual(compare_result("test", {1}, {1}, 100, 20)["speedup"], 5)

    def test_scan_uses_whole_fields_and_excludes_unknown_years_when_filtered(self):
        documents = [
            ScanDocument(1, frozenset({"队列", "排序"}), frozenset({"陈一"}), frozenset({"算法"}), 2024),
            ScanDocument(2, frozenset({"队列", "排序"}), frozenset({"陈一"}), frozenset({"算法"}), None),
            ScanDocument(3, frozenset({"队列"}), frozenset({"陈一"}), frozenset({"算法"}), 2024),
        ]
        terms = frozenset({"队列", "排序"})
        self.assertEqual(scan_ids(documents, terms, SearchFilters(author="陈一", year_to=2024)), {1})
        self.assertEqual(scan_ids(documents, terms, SearchFilters(author="陈")), set())

    def test_real_10000_document_route_loads_the_shared_file_and_keeps_fixtures_unchanged(self):
        corpus = BACKEND.parent / "data/generated/papers_10000.json"
        samples = [corpus, *(BACKEND / f"tests/fixtures/papers_{count}.json" for count in (30, 300))]
        before = [path.read_bytes() for path in samples]
        analyzer = TermAnalyzer.from_file(BACKEND / "resources/synonyms.json")
        app = FastAPI()
        app.include_router(create_benchmark_router(analyzer, corpus), prefix="/api/v1")
        with (
            patch.object(benchmark, "REPETITIONS", 2),
            patch.object(benchmark, "load_samples", wraps=benchmark.load_samples) as load,
            TestClient(app) as client,
        ):
            response = client.post("/api/v1/benchmarks/search")
            load.assert_called_once_with(corpus)

        self.assertEqual(response.status_code, 200)
        report = response.json()
        self.assertEqual(report["document_count"], 10_000)
        self.assertGreater(report["index_build_ms"], 0)
        self.assertEqual(len(report["items"]), 4)
        self.assertTrue(all(item["same_ids"] for item in report["items"]))
        self.assertTrue(all(item["matches"] > 0 for item in report["items"][:-1]))
        self.assertEqual(report["items"][-1]["matches"], 0)
        self.assertEqual([path.read_bytes() for path in samples], before)
