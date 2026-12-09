"""Run the RSS and benchmark HTTP acceptance checks against the production entry point."""

import hashlib
import json
import os
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from paper_search.database import Database
from stage1_smoke import ROOT, expect_json, multipart, request, service

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "rss"


class SampleFeeds(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/disconnected.xml":
            self.close_connection = True
            return
        super().do_GET()

    def log_message(self, *_args):
        pass


@contextmanager
def serve_fixtures():
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(SampleFeeds, directory=FIXTURES)) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def check(base, route, *, method="GET", status=200, timeout=10):
    result = expect_json(base, route, method=method, status=status, timeout=timeout)
    print(f"{method} /api/v1{route} -> {status} {json.dumps(result, ensure_ascii=False)}")
    return result


def run():
    with TemporaryDirectory(prefix="stage3-", dir=ROOT / "data") as temporary, serve_fixtures() as feed_base:
        work = Path(temporary)
        db = Database(work / "library.sqlite3")
        config = work / "feeds.json"
        feeds = [{"url": f"{feed_base}/library.xml"}, {"url": f"{feed_base}/partner.xml", "name": "研究合作源"}]
        config.write_text(json.dumps(feeds, ensure_ascii=False), encoding="utf-8")
        environment = os.environ | {"PAPER_SEARCH_DB": str(db.path), "PAPER_SEARCH_RSS_FEEDS": str(config),
                                    "PYTHONPATH": str(ROOT / "backend" / "src"), "PYTHONUTF8": "1",
                                    "NO_PROXY": "localhost,127.0.0.1"}
        with service(environment, work / "first.log") as base:
            assert check(base, "/recommendations") == {"updated_at": None, "items": []}
            csv = ("title,authors,year,keywords,abstract\n"
                   "检索方法,,,倒排索引;Vector Search,\n"
                   "排序方法,,,学习排序,\n").encode("utf-8")
            body, content_type = multipart(("papers.csv", csv))
            status, _, result = request(base, "/papers/import", body=body, content_type=content_type)
            assert status == 200 and result["imported"] == 2
            first, second = [item["paper_id"] for item in result["items"]]

            cached = check(base, "/recommendations/refresh", method="POST")
            assert cached["updated_at"].endswith("Z")
            combined, undated = cached["items"]
            assert combined == {
                "title": "学习排序与倒排索引", "url": "https://example.org/articles/indexing", "source": "研究合作源",
                "published_at": "2026-12-08T10:00:00Z",
                "matched_keywords": ["Vector Search", "倒排索引", "学习排序"],
                "related_papers": [{"paper_id": first, "title": "检索方法"}, {"paper_id": second, "title": "排序方法"}],
            }
            assert undated["published_at"] is None and undated["source"] == "图书馆研究通讯"
            assert undated["matched_keywords"] == ["学习排序"]
            assert check(base, "/recommendations") == cached

            assert request(base, f"/papers/{second}", method="DELETE")[0] == 204
            after_delete = check(base, "/recommendations")
            assert after_delete["updated_at"] == cached["updated_at"] and len(after_delete["items"]) == 1
            assert after_delete["items"][0]["related_papers"] == [{"paper_id": first, "title": "检索方法"}]
            assert after_delete["items"][0]["matched_keywords"] == ["Vector Search", "倒排索引"]

            refreshed = check(base, "/recommendations/refresh", method="POST")
            assert refreshed["items"] == after_delete["items"]
            config.write_text(json.dumps([feeds[0], {"url": f"{feed_base}/disconnected.xml"}]), encoding="utf-8")
            failure = check(base, "/recommendations/refresh", method="POST", status=503)
            assert failure["error"]["code"] == "feed_unavailable"
            assert check(base, "/recommendations") == refreshed

            records = db.search_records()
            dataset = ROOT / "data" / "generated" / "papers_10000.json"
            checksum = hashlib.sha256(dataset.read_bytes()).digest()
            report = check(base, "/benchmarks/search", method="POST", timeout=180)
            assert report["document_count"] == 10_000 and report["index_build_ms"] >= 0
            assert report["items"] and all(row["same_ids"] is True for row in report["items"])
            assert db.search_records() == records and hashlib.sha256(dataset.read_bytes()).digest() == checksum

        with service(environment, work / "restart.log") as base:
            assert check(base, "/recommendations") == refreshed
        print("PASS fixed feeds, offline cache, restart, and isolated 10,000-document benchmark")


if __name__ == "__main__":
    run()
