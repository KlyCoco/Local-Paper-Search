"""Production reads share one index for each committed SQLite snapshot."""

import csv
import io
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from fastapi.testclient import TestClient

from paper_search.database import Database
from paper_search.main import create_app
from paper_search.services.arxiv import ArxivMetadata
from paper_search.services.index import build_index
from test_pdf_metadata import paper_pdf


BUILD = "paper_search.services.index_state.build_index"
HEADER = "title,authors,year,keywords,abstract\n"


class LibraryIndexTests(unittest.TestCase):
    def setUp(self):
        work = Path(self.enterContext(TemporaryDirectory()))
        self.folder = work / "papers"
        self.folder.mkdir()
        self.db = Database(work / "library.sqlite3")
        self.client = self.enterContext(TestClient(create_app(self.db), base_url="http://testserver/api/v1/"))
        self.folder_id = self.db.bind_folder(self.folder)["folder_id"]
        self.build = self.enterContext(patch(BUILD, wraps=build_index))

    def hits(self, word="", **params):
        result = self.client.get("search", params={"q": word, "mode": "exact", **params})
        result.raise_for_status()
        return [hit["paper_id"] for hit in result.json()["items"]]

    def upload(self, rows):
        return self.client.post("papers/import", files={"files": ("records.csv", HEADER + rows)}).json()

    def test_shared_routes_and_committed_batch_outcomes(self):
        rows = "First,,,common,\nSecond,,,common,\n"
        first, second = [item["paper_id"] for item in self.upload(rows)["items"]]
        self.assertEqual(self.hits("common", page_size=1), [first])
        self.assertEqual(self.hits("common", page_size=1, page=2), [second])
        exported = self.client.get("search/export", params={"q": "common", "page_size": 1})
        self.assertEqual([int(r["paper_id"]) for r in csv.DictReader(io.StringIO(exported.text))], [first, second])
        related = f"papers/{first}/related"
        self.assertEqual([e["target"] for e in self.client.get(related).json()["edges"]], [second])
        self.assertEqual(self.build.call_count, 1)

        def append(tags):
            data = {"paper_ids": [first, 999, second], "keywords": tags}
            return [r["status"] for r in self.client.post("papers/batch/keywords", json=data).json()["items"]]

        self.assertEqual(append(["indexedtag"]), ["success", "failed", "success"])
        self.assertEqual(self.hits("indexedtag"), [first, second])
        self.assertEqual(self.client.get(related).json()["edges"][0]["weight"], 2)
        self.assertEqual(self.build.call_count, 2)
        self.assertEqual(append(["INDEXEDTAG"]), ["skipped", "failed", "skipped"])
        self.assertEqual(self.upload(rows)["skipped"], 2)
        self.client.put("recommendations/settings", json={"interests": ["unrelated"], "feeds": []}).raise_for_status()
        self.db.bind_folder(self.folder)
        self.assertEqual(self.hits("indexedtag"), [first, second])
        self.assertEqual(self.build.call_count, 2)

        data = {"items": [{"paper_id": first, "expected_version": 1}, {"paper_id": second, "expected_version": 2}]}
        result = self.client.post("papers/batch/trash", json=data).json()["items"]
        self.assertEqual([r["status"] for r in result], ["success", "failed"])
        self.assertEqual(self.hits("indexedtag"), [second])
        self.assertEqual(self.client.get(related).status_code, 404)
        self.assertEqual(self.build.call_count, 3)
        self.client.post(f"trash/{first}/restore").raise_for_status()
        self.assertEqual(len(self.client.get(related).json()["edges"]), 1)
        self.assertEqual(self.hits("indexedtag"), [first, second])
        self.assertEqual(self.build.call_count, 4)
        self.client.delete(f"papers/{second}").raise_for_status()
        self.assertEqual(self.client.get(related).json()["edges"], [])
        self.assertEqual(self.hits("indexedtag"), [first])
        self.assertEqual(self.build.call_count, 5)
        self.client.patch(f"papers/{first}", json={"keywords": ["editedtag"]}).raise_for_status()
        self.assertEqual(self.hits("editedtag"), [first])
        self.assertEqual(self.hits("indexedtag"), [])
        self.assertEqual(self.build.call_count, 6)

    def test_managed_drop_versions_and_directory_sync(self):
        self.assertEqual(self.hits("oldbody"), [])
        path = self.folder / "source.txt"
        path.write_bytes(b"oldbody")
        selection = {"folder_id": self.folder_id, "relative_paths": [path.name]}
        result = self.client.post("imports/progress", json=selection)
        pid = json.loads(result.text.splitlines()[-1])["result"]["items"][0]["paper_id"]
        self.assertEqual(self.hits("oldbody"), [pid])
        path.write_bytes(b"newbody")
        self.assertEqual(self.client.post("papers/import", json=selection).json()["versioned"], 1)
        self.assertEqual(self.hits("newbody"), [pid])
        self.assertEqual(self.hits("oldbody"), [])
        path.write_bytes(b"synchronizedbody")
        sync = f"folders/{self.folder_id}/sync"
        self.assertEqual(self.client.post(sync).json()["versioned"], 1)
        self.assertEqual(self.hits("synchronizedbody"), [pid])
        self.assertEqual(self.hits("newbody"), [])
        content = paper_pdf(front=False)

        def drop(data):
            response = self.client.post("imports/progress", data={"folder_id": str(self.folder_id)},
                                        files={"files": ("dropped.pdf", data)})
            return json.loads(response.text.splitlines()[-1])["result"]

        pdf = drop(content)["items"][0]["paper_id"]
        self.assertEqual(self.hits("Ordinary"), [pdf])
        (self.folder / "dropped.pdf").write_bytes(b"corrupt")
        self.assertEqual(self.client.post(sync).json()["failed"], 1)
        self.assertEqual(drop(b"corrupt")["failed"], 1)
        self.assertEqual(self.hits("Ordinary"), [pdf])
        self.assertEqual(self.build.call_count, 5)
        path.unlink()
        self.assertEqual(self.client.post(sync).json()["trashed"], 1)
        self.assertEqual(self.hits("synchronizedbody"), [])
        self.assertEqual(self.build.call_count, 6)

    def test_arxiv_import_pdf_backfill_and_manual_lock(self):
        self.assertEqual(self.hits("archivetoken"), [])
        article = ArxivMetadata("2005.11401", title="Archivetoken", authors=("Sample Author",))
        with patch("paper_search.api.arxiv.download_arxiv_pdf", return_value=(paper_pdf(), "sample.pdf", article)):
            result = self.client.post("arxiv/import", json={"identifier": article.identifier}).json()
        pid = result["items"][0]["paper_id"]
        self.assertEqual(self.hits("archivetoken"), [pid])
        self.client.patch(f"papers/{pid}", json={"title": "Archivetoken"}).raise_for_status()
        self.assertEqual(self.hits("archivetoken"), [pid])
        # An older PDF may have neither the publication year nor its source recorded.
        with self.db.connect(write=True) as conn:
            conn.execute("UPDATE papers SET year=NULL WHERE paper_id=?", (pid,))
        self.assertEqual(self.hits(year_from=2021, year_to=2021), [])
        self.assertEqual(self.client.post("papers/metadata/backfill", json={"paper_ids": [pid]}).json()["updated"], 1)
        self.assertEqual(self.hits("archivetoken", year_from=2021, year_to=2021), [pid])
        self.assertEqual(self.db.detail(pid)["metadata_sources"]["title"]["kind"], "manual")
        before = self.build.call_count
        self.client.post("papers/metadata/backfill", json={"paper_ids": [pid]}).raise_for_status()
        self.assertEqual(self.hits("archivetoken"), [pid])
        self.assertEqual(self.build.call_count, before)

    def test_concurrent_expiry_and_commit_during_build(self):
        pid = self.upload("First,,,alpha,\n")["items"][0]["paper_id"]
        self.assertEqual(self.hits("alpha"), [pid])
        self.db.patch_metadata(pid, {"keywords": ["beta"]})
        entered, release = Event(), Event()

        def gated(documents, analyzer):
            if not entered.is_set():
                entered.set()
                self.assertTrue(release.wait(10))
            return build_index(documents, analyzer)

        self.build.side_effect = gated
        with ThreadPoolExecutor(max_workers=8) as pool:
            readers = [pool.submit(self.hits, "gamma") for _ in range(8)]
            try:
                self.assertTrue(entered.wait(10))
                Database(self.db.path).patch_metadata(pid, {"keywords": ["gamma"]})
            finally:
                release.set()
            self.assertEqual([f.result(timeout=12) for f in readers], [[pid]] * 8)
        self.assertEqual(self.build.call_count, 3)  # Cold + discarded beta + shared gamma.
        self.db.patch_metadata(pid, {"keywords": ["delta"]})
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(list(pool.map(self.hits, ["delta"] * 8)), [[pid]] * 8)
        self.assertEqual(self.build.call_count, 4)

    def test_rollback_and_build_failure(self):
        pid = self.upload("First,,,visible,\n")["items"][0]["paper_id"]
        self.assertEqual(self.hits("visible"), [pid])
        revision = self.db.search_revision()
        with self.assertRaisesRegex(ValueError, "abort"), self.db.connect(write=True) as conn:
            conn.execute("UPDATE papers SET title='uncommitted'")
            self.assertEqual(self.hits("uncommitted"), [])
            raise ValueError("abort")
        self.assertEqual(self.db.search_revision(), revision)
        self.assertEqual(self.hits("visible"), [pid])
        self.assertEqual(self.build.call_count, 1)
        self.db.patch_metadata(pid, {"title": "recovered"})
        self.build.side_effect = RuntimeError("simulated build failure")
        with self.assertRaisesRegex(RuntimeError, "simulated build failure"):
            self.hits("recovered")
        self.build.side_effect = None
        self.assertEqual(self.hits("recovered"), [pid])
        self.assertEqual(self.hits("visible"), [pid])
        self.assertEqual(self.build.call_count, 3)

    def test_same_revision_in_another_library_does_not_reuse_old_ids(self):
        pid = self.upload("Old,,,originaltag,\n")["items"][0]["paper_id"]
        self.assertEqual(self.hits("originaltag"), [pid])
        revision = self.db.search_revision()
        other = Database(self.db.path.with_name("replacement.sqlite3"))
        with TestClient(create_app(other)) as client:
            data = {"files": ("records.csv", HEADER + "New,,,othertag,\n")}
            self.assertEqual(client.post("/api/v1/papers/import", files=data).json()["imported"], 1)
        self.assertEqual(other.search_revision()[1], revision[1])
        self.assertNotEqual(other.search_revision()[0], revision[0])
        # All SQLite contexts have closed, so the WAL has been checkpointed.
        other.path.replace(self.db.path)
        self.assertEqual(self.hits("originaltag"), [])
        self.assertEqual(self.hits("othertag"), [pid])
        self.assertEqual(self.build.call_count, 2)
