import unittest
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from paper_search.api.search import create_search_router
from paper_search.services.documents import Document, Location, Segment, load_samples
from paper_search.services.index import build_index
from paper_search.services.terms import TermAnalyzer

BACKEND = Path(__file__).resolve().parents[1]


def client_for(documents, analyzer):
    index = build_index(documents, analyzer)
    app = FastAPI()
    app.include_router(create_search_router(lambda: index), prefix="/api/v1")
    return TestClient(app)


class SearchHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analyzer = TermAnalyzer.from_file(BACKEND / "resources/synonyms.json")
        cls.client = client_for(load_samples(BACKEND / "tests/fixtures/papers_300.json"), cls.analyzer)

    def test_query_and_empty_results(self):
        response = self.client.get("/api/v1/search", params={"q": "按词反查", "page_size": 2})
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertGreater(result["total"], 2)
        self.assertEqual([result["page"], result["page_size"], len(result["items"])], [1, 2, 2])
        self.assertIn("倒排索引", result["items"][0]["matched_terms"])
        self.assertIsNone(result["items"][0]["preview_url"])
        empty = self.client.get("/api/v1/search", params={"q": "no_unique_term_917284", "mode": "exact"})
        self.assertEqual(empty.status_code, 200)
        self.assertEqual(empty.json(), {"items": [], "total": 0, "page": 1, "page_size": 20})

    def test_api_error_envelope(self):
        for parameters in ({"mode": "other"}, {"page_size": 101}, {"page": 0}, {"year_from": "invalid"},
                           {"year_from": 2025, "year_to": 2024}):
            with self.subTest(parameters=parameters):
                response = self.client.get("/api/v1/search", params=parameters)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.json()["error"]["code"], "invalid_query")
                self.assertTrue(response.json()["error"]["message"])

    def test_explicit_location_and_version_url(self):
        document = Document(17, 2, "课件", segments=(Segment("倒排索引。", Location("pdf_page", 8)),),
                            has_preview=True)
        with client_for([document], self.analyzer) as client:
            item = client.get("/api/v1/search", params={"q": "倒排索引", "mode": "exact"}).json()["items"][0]
        self.assertEqual(item["location"], {"kind": "pdf_page", "number": 8})
        self.assertEqual(item["version"], 2)
        self.assertEqual(item["preview_url"], "/api/v1/papers/17/versions/2/preview?page=8")
