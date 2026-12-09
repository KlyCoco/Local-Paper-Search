import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Event
from time import perf_counter_ns
from unittest.mock import Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from paper_search.api.search import create_search_router
from paper_search.services import index_state
from paper_search.services.documents import Document, Segment, load_samples
from paper_search.services.index_state import IndexState, PublishConflict
from paper_search.services.search import SearchQuery, search
from paper_search.services.terms import TermAnalyzer

BACKEND = Path(__file__).resolve().parents[1]


class SqliteTestRepository:
    """A test double with actual transaction behavior and an active-version pointer."""

    def __init__(self, connection):
        self.connection = connection
        self.connection.execute("CREATE TABLE active(paper_id INTEGER PRIMARY KEY, version INTEGER)")

    def versions(self):
        return dict(self.connection.execute("SELECT paper_id, version FROM active ORDER BY paper_id"))

    def commit(self, changes, *, expected, fail=False):
        with self.connection:
            if self.versions() != expected:
                raise PublishConflict("仓储中的活动版本已变化")
            for paper_id, document in changes.items():
                if document is None:
                    self.connection.execute("DELETE FROM active WHERE paper_id=?", (paper_id,))
                else:
                    self.connection.execute(
                        "INSERT INTO active VALUES (?, ?) ON CONFLICT (paper_id) DO UPDATE SET version=excluded.version",
                        (paper_id, document.version),
                    )
            if fail:
                raise sqlite3.OperationalError("模拟 SQLite 提交失败")


class SearchStateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analyzer = TermAnalyzer.from_file(BACKEND / "resources/synonyms.json")

    def setUp(self):
        connection = sqlite3.connect(":memory:", check_same_thread=False)
        self.addCleanup(connection.close)
        self.repository = SqliteTestRepository(connection)

    def test_failed_v2_index_and_transaction_keep_list_and_search_on_v1(self):
        v1 = Document(17, 1, "版本甲", segments=(Segment("firstversion"),))
        v2 = Document(17, 2, "版本乙", segments=(Segment("secondversion"),))
        state = IndexState([v1], self.analyzer)
        self.repository.commit({17: v1}, expected={})
        app = FastAPI()
        app.include_router(create_search_router(state.read_index), prefix="/api/v1")

        @app.get("/api/v1/papers")
        def list_versions():
            return state.read_consistently(self.repository.versions)

        original = state.capture()

        def check_active(client, version, expected_match, absent_match):
            listed = client.get("/api/v1/papers").json()
            self.assertEqual(listed, {"17": version})
            active = client.get("/api/v1/search", params={"q": expected_match, "mode": "exact"}).json()
            self.assertEqual(active["items"][0]["version"], version)
            missing = client.get("/api/v1/search", params={"q": absent_match, "mode": "exact"}).json()
            self.assertEqual(missing["total"], 0)

        with TestClient(app) as client:
            with patch.object(index_state, "build_index", side_effect=ValueError("模拟构建失败")):
                with self.assertRaisesRegex(ValueError, "构建失败"):
                    state.prepare_batch(original, {17: v2})
            check_active(client, 1, "firstversion", "secondversion")
            batch = state.prepare_batch(original, {17: v2})
            with self.assertRaises(sqlite3.OperationalError):
                state.publish(batch, lambda: self.repository.commit({17: v2}, expected={17: 1}, fail=True))
            check_active(client, 1, "firstversion", "secondversion")
            state.publish(batch, lambda: self.repository.commit({17: v2}, expected={17: 1}))
            check_active(client, 2, "secondversion", "firstversion")
            no_op = state.prepare_batch(state.capture(), {17: v2})
            commit = Mock()
            state.publish(no_op, commit)
            commit.assert_not_called()
            self.assertEqual(no_op.rebuild_count, 0)
        rebuilt = IndexState([v2] if self.repository.versions() == {17: 2} else [v1], self.analyzer)
        self.assertEqual(search(rebuilt.read_index(), SearchQuery("secondversion", "exact"))["total"], 1)

    def test_preparation_keeps_v1_and_delayed_batch_does_not_overwrite_v3(self):
        v1 = Document(17, 1, "版本甲")
        v2 = replace(v1, version=2, title="版本乙")
        v3 = replace(v1, version=3, title="版本丙")
        state = IndexState([v1], self.analyzer)
        base = state.capture()
        started, release = Event(), Event()
        build = index_state.build_index

        def paused_build(documents, analyzer):
            prepared = list(documents)
            if prepared == [v2]:
                started.set()
                if not release.wait(5):
                    raise TimeoutError("等待发布测试同步点失败")
            return build(prepared, analyzer)

        with patch.object(index_state, "build_index", side_effect=paused_build), ThreadPoolExecutor() as executor:
            delayed = executor.submit(state.prepare_batch, base, {17: v2})
            try:
                self.assertTrue(started.wait(5))
                self.assertEqual(state.read_index().documents[17], v1)
                ready = state.prepare_batch(base, {17: v3})
                state.publish(ready, lambda: None)
            finally:
                release.set()
            outdated = delayed.result(timeout=5)
        commit = Mock()
        with self.assertRaises(PublishConflict):
            state.publish(outdated, commit)
        commit.assert_not_called()
        with self.assertRaises(PublishConflict):
            state.prepare_batch(state.capture(), {17: v2})
        self.assertEqual(state.read_index().documents[17], v3)

    def test_one_rebuild_for_a_270_document_batch(self):
        documents = load_samples(BACKEND / "tests/fixtures/papers_300.json")
        initial = {document.paper_id: document for document in documents[:30]}
        changes = {document.paper_id: document for document in documents[30:]}
        state = IndexState(initial.values(), self.analyzer)
        self.repository.commit(initial, expected={})
        before = self.repository.versions()
        start = perf_counter_ns()
        with patch.object(index_state, "build_index", wraps=index_state.build_index) as builds:
            batch = state.prepare_batch(state.capture(), changes)
            self.assertEqual(len(state.read_index().documents), 30)
            state.publish(batch, lambda: self.repository.commit(changes, expected=before))
            builds.assert_called_once()
        elapsed_ms = (perf_counter_ns() - start) / 1_000_000
        self.assertEqual(batch.rebuild_count, 1)
        self.assertGreater(batch.rebuild_ms, 0)
        self.assertEqual(len(self.repository.versions()), 300)
        self.assertEqual(len(state.read_index().documents), 300)
        print(f"\nBATCH 30 -> 300, rebuilds={builds.call_count}, "
              f"index_build_ms={batch.rebuild_ms:.3f}, batch_elapsed_ms={elapsed_ms:.3f}", flush=True)

    def test_metadata_and_recycle_changes_update_active_view(self):
        original = Document(1, 1, "文章", keywords=("队列",))
        altered = replace(original, keywords=("倒排索引",))
        state = IndexState([original], self.analyzer)
        for change, expected in ((altered, "倒排索引"), (None, None), (altered, "倒排索引")):
            batch = state.prepare_batch(state.capture(), {1: change})
            state.publish(batch, lambda: None)
            index = state.read_index()
            self.assertNotIn("队列", index.postings)
            if expected is None:
                self.assertEqual(len(index.documents), 0)
            else:
                self.assertEqual(len(index.postings[expected]), 1)
                self.assertEqual(index.keywords[expected], {1})
