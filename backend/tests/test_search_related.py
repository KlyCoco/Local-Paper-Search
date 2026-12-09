import unittest
from dataclasses import replace
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from paper_search.api.related import create_related_router
from paper_search.services.documents import Document, load_samples
from paper_search.services.index_state import IndexState
from paper_search.services.related import related_papers
from paper_search.services.terms import TermAnalyzer

BACKEND = Path(__file__).resolve().parents[1]


class RelatedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analyzer = TermAnalyzer.from_file(BACKEND / "resources/synonyms.json")

    def test_weight_order_limit_unknown_and_link_changes(self):
        center = Document(1, 1, "中心", keywords=("队列", " FIFO ", "ＦＩＦＯ", ""))
        second = Document(2, 1, "乙", keywords=("FIFO", "队列"))
        lonely = Document(5, 1, "孤立", keywords=("先进先出",))
        empty_kw = Document(6, 1, "无关键词文献")
        state = IndexState([
            center, second, Document(4, 1, "丁", keywords=("队列",)),
            Document(3, 1, "丙", keywords=("FIFO",)), lonely, empty_kw,
        ], self.analyzer)
        graph = related_papers(state.read_index(), 1)
        self.assertEqual([n["paper_id"] for n in graph["nodes"]], [1, 2, 3, 4])
        self.assertEqual(graph["edges"], [
            {"source": 1, "target": 2, "weight": 2, "shared_keywords": ["队列", " FIFO "]},
            {"source": 1, "target": 3, "weight": 1, "shared_keywords": [" FIFO "]},
            {"source": 1, "target": 4, "weight": 1, "shared_keywords": ["队列"]},
        ])
        self.assertEqual(graph["center_keywords"], ["队列", " FIFO "])
        self.assertEqual(related_papers(state.read_index(), 1, 1)["edges"], graph["edges"][:1])
        self.assertEqual(
            related_papers(state.read_index(), 5),
            {"nodes": [{"paper_id": 5, "title": "孤立"}], "edges": [], "center_keywords": ["先进先出"]},
        )
        self.assertEqual(
            related_papers(state.read_index(), 6),
            {"nodes": [{"paper_id": 6, "title": "无关键词文献"}], "edges": [], "center_keywords": []},
        )
        self.assertIsNone(related_papers(state.read_index(), 9))
        altered = replace(second, keywords=("队列",))
        for change, weight in ((altered, 1), (None, None), (second, 2)):
            batch = state.prepare_batch(state.capture(), {2: change})
            state.publish(batch, lambda: None)
            updated = related_papers(state.read_index(), 1)
            weights = {edge["target"]: edge["weight"] for edge in updated["edges"]}
            self.assertEqual(weights.get(2), weight)

    def test_sample_related_route(self):
        state = IndexState(load_samples(BACKEND / "tests/fixtures/papers_300.json"), self.analyzer)
        app = FastAPI()
        app.include_router(create_related_router(state.read_index), prefix="/api/v1")
        with TestClient(app) as client:
            result = client.get("/api/v1/papers/1/related", params={"limit": 2})
            self.assertEqual(result.status_code, 200)
            self.assertEqual(len(result.json()["edges"]), 2)
            self.assertEqual(result.json()["nodes"][0]["paper_id"], 1)
            missing = client.get("/api/v1/papers/301/related")
            self.assertEqual(missing.status_code, 404)
            self.assertEqual(missing.json()["error"]["code"], "paper_not_found")
            invalid = client.get("/api/v1/papers/1/related", params={"limit": 51})
            self.assertEqual(invalid.status_code, 422)
