import csv
import unittest
from io import StringIO
from pathlib import Path

from paper_search.services.documents import Document, load_samples
from paper_search.services.terms import TermAnalyzer

from test_search_http import client_for

BACKEND = Path(__file__).resolve().parents[1]


class ExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analyzer = TermAnalyzer.from_file(BACKEND / "resources/synonyms.json")

    def test_csv_round_trip_and_full_match_order(self):
        documents = [
            Document(2, 1, '队列, "实践"', ("作者甲", "作者乙"), 2025, ("先进先出", "队列"), '第一行，"示例"\n第二行'),
            Document(3, 1, "队列扩展", year=2024, keywords=("扩展",)),
            Document(1, 1, "队列", keywords=("队列",)),
        ]
        with client_for(documents, self.analyzer) as client:
            parameters = {"q": "队列", "mode": "exact", "page_size": 1}
            search_page = client.get("/api/v1/search", params=parameters).json()
            full = client.get("/api/v1/search", params={**parameters, "page_size": 100}).json()
            result = client.get("/api/v1/search/export", params={**parameters, "page": 2})
        self.assertEqual(search_page["total"], 3)
        self.assertEqual(len(search_page["items"]), 1)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers["content-type"], "text/csv; charset=utf-8")
        self.assertEqual(result.headers["content-disposition"], 'attachment; filename="search-results.csv"')
        rows = list(csv.DictReader(StringIO(result.content.decode("utf-8"), newline="")))
        self.assertEqual([int(row["paper_id"]) for row in rows], [item["paper_id"] for item in full["items"]])
        self.assertEqual([float(row["score"]) for row in rows], [item["score"] for item in full["items"]])
        by_id = {row["paper_id"]: row for row in rows}
        self.assertEqual(by_id["2"]["title"], documents[0].title)
        self.assertEqual(by_id["2"]["authors"], "作者甲;作者乙")
        self.assertEqual(by_id["2"]["keywords"], "先进先出;队列")
        self.assertEqual(by_id["2"]["abstract"], documents[0].abstract)
        self.assertEqual((by_id["1"]["year"], by_id["1"]["abstract"]), ("", ""))

    def test_filter_match_and_error_consistency_on_300_documents(self):
        documents = load_samples(BACKEND / "tests/fixtures/papers_300.json")
        parameters = {"q": "按词反查", "mode": "fuzzy", "year_from": 2024, "page_size": 100}
        with client_for(documents, self.analyzer) as client:
            all_hits = client.get("/api/v1/search", params=parameters).json()["items"]
            response = client.get("/api/v1/search/export", params=parameters)
            invalid = client.get("/api/v1/search/export", params={"year_from": 2025, "year_to": 2024})
        rows = list(csv.DictReader(StringIO(response.text, newline="")))
        self.assertEqual([int(row["paper_id"]) for row in rows], [item["paper_id"] for item in all_hits])
        self.assertEqual(invalid.status_code, 422)
        self.assertEqual(invalid.json()["error"]["code"], "invalid_query")
