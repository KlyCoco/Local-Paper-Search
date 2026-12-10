import csv
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from paper_search.database import Database
from paper_search.main import create_app


def _csv_bytes(rows: list[tuple[str, str, str, str, str]]) -> bytes:
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(("title", "authors", "year", "keywords", "abstract"))
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


class KeywordAliasTests(unittest.TestCase):
    def _open_client(self, db_path: Path) -> TestClient:
        return self.enterContext(TestClient(create_app(Database(db_path))))

    def _import_csv(self, client: TestClient, filename: str, rows: list[tuple[str, str, str, str, str]]) -> list[int]:
        response = client.post(
            "/api/v1/papers/import",
            files={"files": (filename, _csv_bytes(rows), "text/csv")},
        )
        self.assertEqual(response.status_code, 200)
        items = response.json()["items"]
        self.assertEqual([item["status"] for item in items], ["imported"] * len(rows))
        return [item["paper_id"] for item in items]

    def test_gnn_singular_plural_equivalence_across_official_apis(self):
        tmp = self.enterContext(TemporaryDirectory())
        db_path = Path(tmp) / "aliases.sqlite3"
        client = self._open_client(db_path)

        paper_a, paper_b, paper_c = self._import_csv(client, "gnn.csv", [
            ("Paper A", "Alice", "2024", "Graph neural networks", "Alpha study"),
            ("Paper B", "Bob", "2024", "graph neural network", "Beta study"),
            ("Paper C", "Carol", "2024", "Graph neural networks", "Gamma study"),
        ])

        # 1. Related graph: any paper connects to the other two with weight 1.
        for center in (paper_a, paper_b, paper_c):
            graph = client.get(f"/api/v1/papers/{center}/related").json()
            expected_others = {paper_a, paper_b, paper_c} - {center}
            self.assertEqual(
                {(edge["target"], edge["weight"]) for edge in graph["edges"]},
                {(other, 1) for other in expected_others},
            )

        # 2. Keyword filter hits all 3 for singular, plural, and case/full-width variants.
        for variant in (
            "graph neural network",
            "graph neural networks",
            "Graph neural networks",
            "GRAPH NEURAL NETWORK",
            "Graph Neural Networks",
            " Ｇｒａｐｈ  Neural  Networks ",
        ):
            with self.subTest(variant=variant):
                res = client.get("/api/v1/search", params={"keyword": variant}).json()
                self.assertEqual(res["total"], 3)
                self.assertEqual({item["paper_id"] for item in res["items"]}, {paper_a, paper_b, paper_c})

        # Search CSV and paper details preserve original spellings.
        self.assertEqual(client.get(f"/api/v1/papers/{paper_a}").json()["keywords"], ["Graph neural networks"])
        self.assertEqual(client.get(f"/api/v1/papers/{paper_b}").json()["keywords"], ["graph neural network"])
        self.assertEqual(client.get(f"/api/v1/papers/{paper_c}").json()["keywords"], ["Graph neural networks"])

        export_resp = client.get("/api/v1/search/export", params={"keyword": "graph neural network"})
        self.assertEqual(export_resp.status_code, 200)
        exported_rows = list(csv.DictReader(io.StringIO(export_resp.text)))
        self.assertEqual(
            {int(row["paper_id"]): row["keywords"] for row in exported_rows},
            {
                paper_a: "Graph neural networks",
                paper_b: "graph neural network",
                paper_c: "Graph neural networks",
            },
        )

        # Hot topics and stats CSV aggregate all 3 under one entry.
        stats = client.get("/api/v1/stats").json()
        self.assertEqual(stats["hot_keywords"], [{"keyword": "Graph neural networks", "count": 3}])

        stats_csv = client.get("/api/v1/stats/export")
        self.assertEqual(stats_csv.status_code, 200)
        hot_rows = [
            row for row in csv.DictReader(io.StringIO(stats_csv.text))
            if row["metric"] == "hot_keywords"
        ]
        self.assertEqual(hot_rows, [{"metric": "hot_keywords", "label": "Graph neural networks", "count": "3"}])

    def test_single_paper_both_forms_batch_append_and_manual_save(self):
        tmp = self.enterContext(TemporaryDirectory())
        db_path = Path(tmp) / "dedup.sqlite3"
        client = self._open_client(db_path)

        paper_a, paper_b, paper_d = self._import_csv(client, "dedup.csv", [
            ("Paper A", "Alice", "2024", "Graph neural networks", "Alpha"),
            ("Paper B", "Bob", "2024", "graph neural network", "Beta"),
            ("Paper D", "Dave", "2024", "Graph neural networks;graph neural network", "Delta"),
        ])

        # Paper D has both singular and plural: hot topics count D once, edge weight adds 1.
        stats = client.get("/api/v1/stats").json()
        self.assertEqual(stats["hot_keywords"], [{"keyword": "Graph neural networks", "count": 3}])

        for center in (paper_a, paper_b, paper_d):
            edges = client.get(f"/api/v1/papers/{center}/related").json()["edges"]
            self.assertEqual(
                {(edge["target"], edge["weight"]) for edge in edges},
                {(other, 1) for other in {paper_a, paper_b, paper_d} - {center}},
            )

        # Batch append equivalent tag: skipped, no duplicate, original spelling preserved.
        batch_b = client.post(
            "/api/v1/papers/batch/keywords",
            json={"paper_ids": [paper_b], "keywords": ["Graph neural networks"]},
        ).json()["items"]
        self.assertEqual(batch_b[0]["status"], "skipped")
        self.assertEqual(client.get(f"/api/v1/papers/{paper_b}").json()["keywords"], ["graph neural network"])

        batch_a = client.post(
            "/api/v1/papers/batch/keywords",
            json={"paper_ids": [paper_a], "keywords": ["graph neural network"]},
        ).json()["items"]
        self.assertEqual(batch_a[0]["status"], "skipped")
        self.assertEqual(client.get(f"/api/v1/papers/{paper_a}").json()["keywords"], ["Graph neural networks"])

        # Single-paper manual save deduplicates equivalent tags while keeping first spelling.
        patched = client.patch(
            f"/api/v1/papers/{paper_b}",
            json={"keywords": ["graph neural network", "Graph neural networks"]},
        )
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(patched.json()["keywords"], ["graph neural network"])

    def test_existing_db_no_reimport_and_no_spillover_to_other_tags_authors_or_body(self):
        tmp = self.enterContext(TemporaryDirectory())
        db_path = Path(tmp) / "legacy.sqlite3"

        # Populate a temporary DB first, then reopen with a fresh app instance (simulating pre-existing DB).
        seed_db = Database(db_path)
        with TestClient(create_app(seed_db)) as seed_client:
            p_a, p_b, p_c, p_e, p_f, p_g, p_h, p_gnn = self._import_csv(seed_client, "legacy.csv", [
                ("Paper A", "Alice", "2024", "Graph neural networks", "alpha body"),
                ("Paper B", "Bob", "2024", "graph neural network", "beta body"),
                ("Paper C", "Carol", "2024", "Graph neural networks", "gamma body"),
                ("Control Plural", "Dan", "2024", "neural networks", "uses neural networks"),
                ("Control Singular", "Eve", "2024", "neural network", "uses neural network"),
                ("Author Plural", "Graph neural networks", "2024", "vision", "graph neural networks method"),
                ("Author Singular", "graph neural network", "2024", "nlp", "graph neural network method"),
                ("Acronym Paper", "Frank", "2024", "GNN", "gnn overview"),
            ])

        # Reopen fresh app on the saved DB without re-importing.
        client = self._open_client(db_path)

        # Stored raw JSON in SQLite still keeps original spellings.
        with Database(db_path).connect() as conn:
            stored = {
                row["paper_id"]: json.loads(row["keywords"])
                for row in conn.execute("SELECT paper_id, keywords FROM papers").fetchall()
            }
        self.assertEqual(stored[p_a], ["Graph neural networks"])
        self.assertEqual(stored[p_b], ["graph neural network"])
        self.assertEqual(stored[p_c], ["Graph neural networks"])

        # A, B, C are linked and matched without re-import.
        for center in (p_a, p_b, p_c):
            edges = client.get(f"/api/v1/papers/{center}/related").json()["edges"]
            self.assertEqual(
                {(edge["target"], edge["weight"]) for edge in edges},
                {(other, 1) for other in {p_a, p_b, p_c} - {center}},
            )
        self.assertEqual(
            {item["paper_id"] for item in client.get("/api/v1/search", params={"keyword": "graph neural network"}).json()["items"]},
            {p_a, p_b, p_c},
        )

        # Control 1: unrelated English plural/singular tags do NOT merge.
        self.assertEqual(
            {item["paper_id"] for item in client.get("/api/v1/search", params={"keyword": "neural networks"}).json()["items"]},
            {p_e},
        )
        self.assertEqual(
            {item["paper_id"] for item in client.get("/api/v1/search", params={"keyword": "neural network"}).json()["items"]},
            {p_f},
        )
        self.assertEqual(client.get(f"/api/v1/papers/{p_e}/related").json()["edges"], [])
        self.assertEqual(client.get(f"/api/v1/papers/{p_f}/related").json()["edges"], [])

        # Control 2: GNN acronym does NOT merge with graph neural network(s).
        self.assertEqual(
            {item["paper_id"] for item in client.get("/api/v1/search", params={"keyword": "GNN"}).json()["items"]},
            {p_gnn},
        )
        self.assertEqual(client.get(f"/api/v1/papers/{p_gnn}/related").json()["edges"], [])

        # Control 3: author filter does NOT apply tag alias rule (case-insensitive only).
        self.assertEqual(
            {item["paper_id"] for item in client.get("/api/v1/search", params={"author": "graph neural networks"}).json()["items"]},
            {p_g},
        )
        self.assertEqual(
            {item["paper_id"] for item in client.get("/api/v1/search", params={"author": "Graph neural network"}).json()["items"]},
            {p_h},
        )

        # Control 4: exact full-text search & body tokenization do NOT merge singular/plural.
        exact_plural = client.get("/api/v1/search", params={"q": "graph neural networks", "mode": "exact"}).json()["items"]
        exact_singular = client.get("/api/v1/search", params={"q": "graph neural network", "mode": "exact"}).json()["items"]
        self.assertIn(p_g, {item["paper_id"] for item in exact_plural})
        self.assertNotIn(p_h, {item["paper_id"] for item in exact_plural})
        self.assertIn(p_h, {item["paper_id"] for item in exact_singular})
        self.assertNotIn(p_g, {item["paper_id"] for item in exact_singular})
