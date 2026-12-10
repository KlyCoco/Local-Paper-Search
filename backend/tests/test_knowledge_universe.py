import csv
import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from paper_search.database import Database
from paper_search.knowledge_universe_dev import create_knowledge_universe_app


class KnowledgeUniverseTests(unittest.TestCase):
    endpoint = "/api/v1/knowledge-universe"

    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        app = create_knowledge_universe_app(Database(Path(directory) / "test.sqlite3"))
        self.client = self.enterContext(TestClient(app))

    def import_rows(self, rows):
        stream = io.StringIO()
        writer = csv.writer(stream)
        writer.writerow(("title", "authors", "year", "keywords", "abstract"))
        writer.writerows((title, "文献作者", "2025", keywords, title) for title, keywords in rows)
        response = self.client.post(
            "/api/v1/papers/import",
            files={"files": ("articles.csv", stream.getvalue().encode(), "text/csv")},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["status"] for item in response.json()["items"]], ["imported"] * len(rows))
        return [str(item["paper_id"]) for item in response.json()["items"]]

    def test_graph_matches_stats_and_document_coverage(self):
        a, b, _ = self.import_rows([
            ("A study", "Graph neural networks;graph neural network; Optimization"),
            ("B study", "GRAPH NEURAL NETWORK;Optimization;Forecast"),
            ("C study", ""),
        ])
        graph = self.client.get(self.endpoint).json()
        stats = self.client.get("/api/v1/stats").json()
        self.assertEqual(graph["paper_count"], stats["total"])
        self.assertEqual(graph["core_frequency"], 2)
        self.assertEqual(
            {node["label"]: node["count"] for node in graph["nodes"]},
            {node["keyword"]: node["count"] for node in stats["hot_keywords"]},
        )
        forecast = "forecast"
        gnn = "graph neural network"
        opt = "optimization"
        self.assertEqual({(link["source"], link["target"]): link["count"] for link in graph["links"]},
                         {(forecast, gnn): 1, (forecast, opt): 1, (gnn, opt): 2})
        match = self.client.get(self.endpoint + "/keywords", params={"q": "Ｇｒａｐｈ Neural Networks"}).json()
        self.assertEqual(match["items"][0]["id"], gnn)
        detail = self.client.get(self.endpoint + "/keyword", params={"keyword": gnn, "page_size": 1}).json()
        self.assertEqual(detail["papers"][0]["paper_id"], b)
        self.assertEqual(detail["neighbors"][0]["strength"], 1)
        page_two = self.client.get(
            self.endpoint + "/keyword", params={"keyword": gnn, "page": 2, "page_size": 1}
        ).json()
        self.assertEqual(page_two["papers"][0]["paper_id"], a)

    def test_empty_and_revision_after_edit_and_delete(self):
        empty = self.client.get(self.endpoint).json()
        self.assertEqual((empty["paper_count"], empty["nodes"], empty["links"]), (0, [], []))
        paper, = self.import_rows([("A study", "First;Second")])
        initial = self.client.get(self.endpoint).json()
        self.assertNotEqual(empty["revision"], initial["revision"])
        self.assertEqual(self.client.patch(f"/api/v1/papers/{paper}", json={"keywords": ["New"]}).status_code, 200)
        changed = self.client.get(self.endpoint).json()
        self.assertNotEqual(initial["revision"], changed["revision"])
        self.assertEqual([node["id"] for node in changed["nodes"]], ["new"])
        self.assertFalse(changed["links"])
        self.assertEqual(self.client.delete(f"/api/v1/papers/{paper}").status_code, 204)
        self.assertEqual(self.client.get(self.endpoint).json()["nodes"], [])
        self.assertEqual(self.client.get(self.endpoint + "/keyword", params={"keyword": "new"}).status_code, 404)

    def test_focus_includes_keywords_outside_the_global_budget(self):
        self.import_rows([(f"Paper {i}", f"Word {i:02};Common") for i in range(15)])
        before = self.client.get(self.endpoint, params={"limit": 10}).json()
        after = self.client.get(self.endpoint, params={"limit": 10, "focus": "word 14"}).json()
        self.assertEqual(len(after["nodes"]), 10)
        self.assertNotIn("word 14", [node["id"] for node in before["nodes"]])
        self.assertIn("word 14", [node["id"] for node in after["nodes"]])
        self.assertIn(("common", "word 14"), [(edge["source"], edge["target"]) for edge in after["links"]])

