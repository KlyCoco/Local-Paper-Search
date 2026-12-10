import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from paper_search.database import Database
from paper_search.main import create_app
from paper_search.services.importer import Importer
from test_pdf_metadata import paper_pdf


class PaperBatchTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.root = Path(tmp)
        self.db = Database(self.root / "batch.sqlite3")
        self.client = self.enterContext(TestClient(create_app(self.db)))
        self.folder = self.db.bind_folder(self.root)["folder_id"]
        self.importer = Importer(self.db)

    def put(self, name, content):
        (self.root / name).write_bytes(content)
        return self.importer.managed(self.folder, [name])[0]["paper_id"]

    def test_pdf_append_and_backfill_preserve_manual_fields_and_order(self):
        pid = self.put("sample.pdf", paper_pdf())
        self.db.patch_metadata(pid, {"abstract": "人工摘要"})
        # Simulate an older library with generated tags and a missing bibliographic field.
        with self.db.connect(write=True) as con:
            con.execute("UPDATE papers SET keywords=?, year=NULL, metadata_sources=? WHERE paper_id=?",
                        (json.dumps(["GNN", "Prior"]), '{"keywords":{"kind":"generated"}}', pid))
        append = {"paper_ids": [888, pid], "keywords": ["ＧＮＮ", " New   Tag ", "new tag", "Last"]}
        rows = self.client.post("/api/v1/papers/batch/keywords", json=append).json()["items"]
        self.assertEqual([r["status"] for r in rows], ["failed", "success"])
        self.assertEqual(rows[0]["code"], "paper_not_found")
        result = self.client.post("/api/v1/papers/metadata/backfill", json={"paper_ids": [pid]}).json()
        self.assertEqual(result["updated"], 1)
        record = self.db.detail(pid)
        self.assertEqual(record["keywords"], ["GNN", "Prior", "New   Tag", "Last"])
        self.assertEqual(record["abstract"], "人工摘要")
        self.assertEqual(record["metadata_sources"]["keywords"]["kind"], "manual")
        self.assertEqual(record["year"], 2021)
        rows = self.client.post("/api/v1/papers/batch/keywords", json=append).json()["items"]
        self.assertEqual(rows[1]["status"], "skipped")

    def test_shared_original_and_stale_version_use_single_delete_protections(self):
        pid = self.put("shared.txt", b"version one")
        self.put("shared.txt", b"version two")
        with self.db.connect(write=True) as con:
            con.execute("""INSERT INTO papers (paper_id, identity, folder_id, source_name, source_path,
                           source_path_key, title, authors, keywords, abstract)
                           SELECT 99, 'legacy:shared', folder_id, source_name, source_path,
                           source_path_key, title, authors, keywords, abstract FROM papers WHERE paper_id=?""", (pid,))
            con.execute("""INSERT INTO versions SELECT 99, 1, digest, created_at, text_status, page_count,
                           snapshot, preview_pdf FROM versions WHERE paper_id=? AND version=2""", (pid,))
        def trash(*pairs):
            return self.client.post("/api/v1/papers/batch/trash", json={
                "items": [{"paper_id": p, "expected_version": v} for p, v in pairs]})
        with patch("paper_search.services.lifecycle.recycle_file") as recycle:
            self.assertEqual(trash((pid, 2), (pid, 1)).status_code, 422)
            self.assertEqual(self.client.post("/api/v1/papers/batch/trash",
                             json={"items": [{"paper_id": pid}]}).status_code, 422)
            self.assertEqual(self.db.list_trash(1, 10)["total"], 0)
            failed, shared = trash((pid, 1), (99, 1)).json()["items"]
            self.assertEqual(failed["code"], "source_conflict")
            self.assertEqual(shared["original_action"], "kept_shared")
            self.assertEqual((self.root / "shared.txt").read_bytes(), b"version two")
            (self.root / "shared.txt").write_bytes(b"changed externally")
            skipped, conflict = trash((99, 1), (pid, 2)).json()["items"]
            self.assertEqual(skipped["status"], "skipped")
            self.assertEqual(conflict["code"], "source_conflict")
            recycle.assert_not_called()
        self.assertEqual((self.root / "shared.txt").read_bytes(), b"changed externally")
        self.assertEqual(self.db.detail(pid)["version"], 2)

    def test_legacy_case_variants_count_once_and_keep_readable_spelling(self):
        header = "title,authors,year,keywords,abstract\n"
        records = ["A,,,GNN;gnn,", "B,,,GNN,", "C,,,gnn,", "D,,,Graph Neural Network,"]
        self.put("labels.csv", (header + "\n".join(records)).encode())
        for center in [1, 2, 3]:
            edges = self.client.get(f"/api/v1/papers/{center}/related").json()["edges"]
            self.assertEqual({(edge["target"], edge["weight"]) for edge in edges},
                             {(other, 1) for other in {1, 2, 3} - {center}})
        for keyword in ["gnn", "GNN", " ＧｎＮ "]:
            items = self.client.get("/api/v1/search", params={"keyword": keyword}).json()["items"]
            self.assertEqual({item["paper_id"] for item in items}, {1, 2, 3})
        stats = self.client.get("/api/v1/stats").json()
        self.assertEqual(stats["hot_keywords"], [{"keyword": "GNN", "count": 3},
                                                 {"keyword": "Graph Neural Network", "count": 1}])
        self.assertEqual(stats["file_types"], [{"type": "CSV", "count": 4}])
        rows = self.client.post("/api/v1/papers/batch/keywords", json={
            "paper_ids": [1, 2, 3], "keywords": ["ＧＮＮ"]}).json()["items"]
        self.assertEqual([r["status"] for r in rows], ["skipped"] * 3)
        self.assertEqual(self.db.detail(1)["keywords"], ["GNN", "gnn"])
        self.assertEqual(self.db.patch_metadata(1, {"keywords": ["gnn", "GNN", "ＧＮＮ"]})["keywords"], ["gnn"])
