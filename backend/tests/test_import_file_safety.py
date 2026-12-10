import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pymupdf
from fastapi.testclient import TestClient

from paper_search.database import Database
from paper_search.errors import LibraryError
from paper_search.main import create_app
from paper_search.services.importer import Importer, folder_inventory
from paper_search.services.lifecycle import Lifecycle


HEADER = "title,authors,year,keywords,abstract\n"


class ImportFileSafetyTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(TemporaryDirectory())
        self.root = Path(temp) / "papers"
        self.child = self.root / "sub"
        self.child.mkdir(parents=True)
        self.db = Database(Path(temp) / "library.sqlite3")
        self.db.initialize()
        self.parent_id = self.db.bind_folder(self.root)["folder_id"]
        self.child_id = self.db.bind_folder(self.child)["folder_id"]
        self.importer = Importer(self.db)
        self.life = Lifecycle(self.db)

    def stream(self, client, **kwargs):
        response = client.post("/api/v1/imports/progress", **kwargs)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.headers["content-type"].startswith("application/x-ndjson"))
        return [json.loads(line) for line in response.iter_lines()]

    def test_overlapping_folders_version_delete_and_restore(self):
        path = self.child / "paper.txt"
        path.write_bytes(b"first")
        first, = self.importer.managed(self.parent_id, ["sub/paper.txt"])
        pid = first["paper_id"]
        skipped, = self.importer.managed(self.child_id, [path.name], skip_duplicates=True)
        self.assertEqual((skipped["status"], skipped["paper_id"]), ("skipped", pid))
        self.assertFalse(skipped.get("duplicate"))
        self.assertEqual(folder_inventory(self.db, self.child_id)[0]["status"], "imported")
        self.db.patch_metadata(pid, {"title": "Manual title"})
        path.write_bytes(b"second")
        update, = self.importer.managed(self.child_id, [path.name], skip_duplicates=True)
        self.assertEqual((update["status"], update["paper_id"], update["version"]), ("versioned", pid, 2))
        self.assertEqual(self.db.snapshot(pid, 1)[1], b"first")
        path.write_bytes(b"third")
        self.assertEqual(self.life.sync(self.child_id)["versioned"], 1)
        self.assertEqual(self.db.list_papers(1, 20)["total"], 1)
        with patch("paper_search.services.lifecycle.recycle_file", side_effect=lambda p, check: (check(), p.unlink())):
            self.life.delete(pid, 3)
        self.assertFalse(path.exists())
        self.assertEqual(self.life.restore(pid)["title"], "Manual title")
        self.assertEqual(path.read_bytes(), b"third")

    def test_main_database_migration_preserves_shared_ids_fields_and_imports(self):
        path = self.child / "legacy.txt"
        path.write_bytes(b"older")
        first, = self.importer.managed(self.parent_id, ["sub/legacy.txt"])
        pid = first["paper_id"]
        path.write_bytes(b"current")
        self.importer.managed(self.parent_id, ["sub/legacy.txt"])
        self.db.patch_metadata(pid, {"title": "Manual A"})
        with self.db.connect(write=True) as con:
            # Recreate the main branch schema and its folder-relative identities.
            con.execute("DROP TABLE managed_row_aliases")
            con.execute("DROP TABLE batch_digests")
            con.execute("DROP INDEX idx_papers_source_path_key")
            con.execute("ALTER TABLE papers DROP COLUMN source_path_key")
            con.execute("ALTER TABLE papers DROP COLUMN source_row_digest")
            con.execute("UPDATE papers SET identity = ? WHERE paper_id = ?", (f"file:{self.parent_id}:sub/legacy.txt", pid))
            con.execute("""INSERT INTO papers (paper_id, identity, folder_id, source_name, source_path, title,
                           authors, year, keywords, abstract, manual_metadata, metadata_sources)
                           SELECT 99, ?, ?, source_name, source_path, title, authors, year, keywords, abstract,
                                  manual_metadata, metadata_sources FROM papers WHERE paper_id = ?""",
                        (f"file:{self.child_id}:legacy.txt", self.child_id, pid))
            con.execute("""INSERT INTO versions SELECT 99, 1, digest, created_at, text_status, page_count,
                           snapshot, preview_pdf FROM versions WHERE paper_id = ? AND version = 2""", (pid,))
            con.execute("""INSERT INTO text_segments SELECT 99, 1, ordinal, text, page, kind, location_number
                           FROM text_segments WHERE paper_id = ? AND version = 2""", (pid,))
        before = self.db.patch_metadata(99, {"abstract": "Manual B"})
        recent = self.db.import_history(None, 1, 10)
        self.db.initialize()
        self.db.initialize()
        self.assertEqual(self.db.selected_folder()["folder_id"], self.child_id)
        self.assertEqual(self.db.import_history(None, 1, 10), recent)
        self.assertEqual(self.db.detail(99), before)
        self.assertEqual(self.db.snapshot(pid, 1)[1], b"older")
        self.assertEqual(self.db.snapshot(pid, 2)[1], b"current")
        for folder, relative, expected in [(self.child_id, path.name, 99), (self.parent_id, "sub/legacy.txt", pid)]:
            item, = self.importer.managed(folder, [relative])
            self.assertEqual((item["status"], item["paper_id"]), ("skipped", expected))
        self.assertEqual(self.db.list_papers(1, 20)["total"], 2)
        with patch("paper_search.services.lifecycle.recycle_file") as recycle:
            self.life.delete(pid, 2)
            recycle.assert_not_called()
        self.assertEqual(path.read_bytes(), b"current")
        path.write_bytes(b"changed on disk")
        with self.assertRaises(LibraryError) as conflict:
            self.life.delete(99, 1)
        self.assertEqual(conflict.exception.code, "source_conflict")
        self.assertEqual(self.db.detail(99), before)
        path.write_bytes(b"current")
        with patch("paper_search.services.lifecycle.recycle_file", side_effect=lambda p, check: (check(), p.unlink())):
            self.life.delete(99, 1)
        self.assertFalse(path.exists())
        self.assertEqual(self.life.restore(pid)["metadata_sources"]["title"]["kind"], "manual")
        self.assertEqual(self.life.restore(99), before)

    def test_progress_csv_append_bad_row_retained_counts_and_persisted_history(self):
        path = self.child / "records.csv"
        selection = {"folder_id": self.child_id, "relative_paths": [path.name]}
        path.write_text(HEADER + "A,,,,\nB,,,,\n", encoding="utf8")
        with TestClient(create_app(self.db)) as client:
            first = self.stream(client, json=selection)[-1]["result"]
            a, b = [i["paper_id"] for i in first["items"]]
            self.db.patch_metadata(b, {"title": "Manual B"})
            path.write_text(HEADER + "A,,,,\nB,,,,\n,,,,\nB,,,,\n", encoding="utf8")
            events = self.stream(client, json=selection)
            result = events[-1]["result"]
            self.assertEqual([i["status"] for i in result["items"]], ["skipped", "skipped", "failed", "imported"])
            self.assertEqual(events[-2]["items"], result["items"])
            duplicate = result["items"][3]["paper_id"]
            self.assertNotEqual(duplicate, b)
            self.assertEqual(self.db.detail(b)["title"], "Manual B")
            listing, = client.get(f"/api/v1/folders/{self.parent_id}/files").json()["items"]
            self.assertEqual(listing["status"], "partial")
            self.assertIn("title", listing["last_error"])
            path.write_text(HEADER + "A,,,,\n", encoding="utf8")
            events = self.stream(client, json=selection)
            result = events[-1]["result"]
            self.assertEqual((result["imported"], result["failed"], result["skipped"], result["retained"]), (0, 0, 1, 2))
            item = result["items"][-1]
            self.assertEqual((item["missing_rows"], item["retained_paper_ids"]), ([2, 4], [b, duplicate]))
            self.assertEqual((events[-2]["done"], events[-2]["retained"], events[-2]["items"][-1]), (1, 2, item))
            self.assertEqual(result["items"][0]["paper_id"], a)
            fields = {"title": "题目,甲", "authors": ["甲", "乙"], "year": 2025,
                      "keywords": ["词一", "词二"], "abstract": "第一行\n第二行,含逗号"}
            self.db.patch_metadata(a, fields)
        with TestClient(create_app(Database(self.db.path))) as client:
            latest, mixed, old = client.get("/api/v1/imports").json()["items"]
            self.assertEqual({key: latest[key] for key in result}, result)
            self.assertEqual((old["retained"], mixed["failed"]), (0, 1))
            exported = client.get("/api/v1/search/export").content
            self.assertIn(b"paper_id,title,authors,year,keywords,abstract,score", exported)
            imported = self.importer.upload("export.csv", exported)
            self.assertEqual([i["status"] for i in imported], ["imported"] * 3)
            self.assertNotIn(a, [i["paper_id"] for i in imported])
            copies = [self.db.detail(i["paper_id"]) for i in imported]
            copy, = [paper for paper in copies if paper["title"] == fields["title"]]
            self.assertEqual({field: copy[field] for field in fields}, fields)

    def test_reorder_modify_duplicate_append_and_empty_templates_and_csv(self):
        for filename in ("template.txt", "records.csv"):
            with self.subTest(filename=filename):
                path = self.root / filename
                def reimport(names):
                    data = ("\n\n".join("title=" + n for n in names) if filename.endswith(".txt")
                            else HEADER + "".join(f"{n},,,,\n" for n in names))
                    path.write_text(data, encoding="utf8")
                    return self.importer.managed(self.parent_id, [filename])
                original = reimport(["A", "B", "B"])
                ids = [item["paper_id"] for item in original]
                self.assertEqual(len(set(ids)), 3)
                self.db.patch_metadata(ids[1], {"title": "Hand edited"})
                for names, statuses in [
                    (["A", "B", "B"], ["skipped"] * 3),
                    (["A", "B", "B", "C"], ["skipped"] * 3 + ["imported"]),
                    (["B", "A", "B", "C"], ["failed", "failed", "skipped", "skipped"]),
                    (["A", "edit", "B", "C", "D"], ["skipped", "failed", "skipped", "skipped", "failed"]),
                    (["A", "insert", "B", "B", "C"], ["skipped", "failed", "skipped", "failed", "failed"]),
                ]:
                    got = reimport(names)
                    self.assertEqual([item["status"] for item in got], statuses)
                    self.assertTrue(all("冲突" in i["message"] for i in got if i["status"] == "failed"))
                retained, = reimport([])
                self.assertEqual(retained["missing_rows"], [1, 2, 3, 4])
                self.assertEqual(self.db.detail(ids[1])["title"], "Hand edited")

    def test_damaged_drop_and_sync_preserve_existing_bytes_and_versions(self):
        path = self.child / "paper.pdf"
        broken = b"broken pdf"
        def drop(client, name):
            events = self.stream(client, data={"folder_id": str(self.child_id)},
                                 files={"files": (name, broken, "application/pdf")})
            self.assertEqual(events[-1]["result"]["failed"], 1)
            self.assertIn("PDF", events[-1]["result"]["items"][0]["message"])
        with TestClient(create_app(self.db)) as client, pymupdf.open() as doc:
            drop(client, path.name)
            self.assertFalse(path.exists())
            path.write_bytes(broken)
            drop(client, path.name)
            self.assertEqual(path.read_bytes(), broken)
            doc.new_page().insert_text((44, 55), "Original paper")
            valid = doc.tobytes()
            path.write_bytes(valid)
            drop(client, path.name)
            self.assertEqual(list(self.child.iterdir()), [path])
            self.assertEqual(path.read_bytes(), valid)
            added, = self.importer.managed(self.child_id, [path.name])
            pid = added["paper_id"]
            old_detail = self.db.detail(pid)
            path.write_bytes(broken)
            report = client.post(f"/api/v1/folders/{self.parent_id}/sync").json()
            self.assertEqual((report["failed"], report["versioned"], report["trashed"]), (1, 0, 0))
            failure, = report["failures"]
            self.assertEqual((failure["paper_id"], failure["version"], failure["source_name"]), (pid, 1, path.name))
            self.assertIn("PDF", failure["message"])
            self.assertEqual(self.db.detail(pid), old_detail)
            self.assertEqual(self.db.snapshot(pid, 1)[1], valid)
            self.assertEqual(len(self.db.history(pid)["items"]), 1)
            duplicate = client.post("/api/v1/imports/progress", data={"folder_id": str(self.child_id)},
                                    files={"files": ("renamed.pdf", valid, "application/pdf")})
            item, = json.loads(duplicate.text.splitlines()[-1])["result"]["items"]
            self.assertEqual((item["status"], item["paper_id"], item["duplicate"]), ("skipped", pid, True))
            self.assertFalse((self.child / "renamed.pdf").exists())

    def test_exact_upload_alias_append_and_trashed_rows(self):
        path = self.root / "copy.csv"
        first = (HEADER + "same,,,,\n").encode()
        uploaded, = self.importer.upload("upload.csv", first)
        path.write_bytes(first)
        alias, = self.importer.managed(self.parent_id, [path.name])
        pid = uploaded["paper_id"]
        self.assertEqual((alias["status"], alias["paper_id"]), ("skipped", pid))
        self.db.patch_metadata(pid, {"authors": ["Edited"]})
        self.life.delete(pid)
        path.write_bytes(first + b"same,,,,\n")
        old, new = self.importer.managed(self.parent_id, [path.name])
        self.assertEqual((old["status"], old["paper_id"], old["in_trash"]), ("skipped", pid, True))
        self.assertEqual(new["status"], "imported")
        self.assertNotEqual(new["paper_id"], pid)
        same = self.importer.upload("renamed.csv", path.read_bytes())
        self.assertEqual([i["status"] for i in same], ["skipped", "skipped"])
        self.assertEqual(self.life.restore(pid)["authors"], ["Edited"])
        self.assertIsNone(self.db.detail(pid)["source_path"])
        changed = self.importer.upload("renamed.csv", path.read_bytes() + b"new,,,,\n")
        self.assertEqual([i["status"] for i in changed], ["imported"] * 3)

    def test_legacy_csv_with_manual_fields_requires_evidence_before_appending(self):
        path = self.child / "old.csv"
        original = (HEADER + "first,,,,\nsecond,,,,\n").encode()
        path.write_bytes(original)
        first, second = self.importer.managed(self.child_id, [path.name])
        with self.db.connect(write=True) as con:
            con.execute("DELETE FROM batch_digests")
            con.execute("""UPDATE papers SET identity = 'record:.csv:' ||
                           (SELECT digest FROM versions WHERE versions.paper_id = papers.paper_id) ||
                           ':' || source_row, source_path_key = NULL, source_row_digest = NULL""")
        self.db.patch_metadata(first["paper_id"], {"abstract": "edited"})
        self.db.initialize()
        same = self.importer.managed(self.parent_id, ["sub/old.csv"])
        self.assertEqual([i["paper_id"] for i in same], [first["paper_id"], second["paper_id"]])
        self.assertEqual([i["status"] for i in same], ["skipped", "skipped"])
        path.write_bytes(original + b"third,,,,\n")
        conflict = self.importer.managed(self.child_id, [path.name])
        self.assertEqual([i["status"] for i in conflict], ["failed", "skipped", "failed"])
        self.assertIn("缺少原始行指纹", conflict[0]["message"])
        self.assertEqual(self.db.detail(first["paper_id"])["abstract"], "edited")
        self.assertEqual(self.db.list_papers(1, 20)["total"], 2)

    def test_mixed_legacy_carrier_without_history_is_still_partial(self):
        path = self.child / "old.csv"
        path.write_text(HEADER + "valid,,,,\n,missing title,,,\n", encoding="utf8")
        good, bad = self.importer.managed(self.child_id, [path.name])
        self.assertEqual((good["status"], bad["status"]), ("imported", "failed"))
        with self.db.connect(write=True) as con:
            con.execute("DELETE FROM import_attempts")
            con.execute("DELETE FROM import_batches")
        entry, = folder_inventory(self.db, self.parent_id)
        self.assertEqual(entry["status"], "partial")
        self.assertIn("第 2 条：title 不能为空", entry["last_error"])
        self.assertEqual(self.db.import_history(None, 1, 10)["total"], 0)
