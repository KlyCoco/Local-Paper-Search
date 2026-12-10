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
            initial = check(base, "/recommendations")
            assert initial["updated_at"] is None and initial["mode"] == "latest" and not initial["items"]
            latest = check(base, "/recommendations/refresh", method="POST")
            assert latest.pop("new_count") == 3
            assert latest["mode"] == "latest" and len(latest["items"]) == 3
            assert all(item["relevance"] is None for item in latest["items"])
            csv = ("title,authors,year,keywords,abstract\n"
                   "信息检索工程,,,倒排索引;Vector Search,向量倒排索引\n"
                   "排序方法,,,学习排序,\n").encode("utf-8")
            body, content_type = multipart(("papers.csv", csv))
            status, _, result = request(base, "/papers/import", body=body, content_type=content_type)
            assert status == 200 and result["imported"] == 2
            first, second = [item["paper_id"] for item in result["items"]]

            reranked = check(base, "/recommendations")
            cached = check(base, "/recommendations/refresh", method="POST")
            assert cached.pop("new_count") == 0
            assert cached["updated_at"].endswith("Z") and cached["mode"] == "personalized"
            assert reranked["updated_at"] == latest["updated_at"] and reranked["items"] == cached["items"]
            assert len(cached["items"]) == 2
            scores = [item["relevance"] for item in cached["items"]]
            assert scores == sorted(scores, reverse=True)
            by_url = {item["url"]: item for item in cached["items"]}
            combined = by_url["https://example.org/articles/indexing"]
            undated = by_url["https://example.org/articles/ranking"]
            assert combined["title"] == "学习排序与倒排索引" and combined["source"] == "研究合作源"
            assert combined["published_at"] == "2026-12-08T10:00:00Z" and combined["abstract"] == "更新版。"
            assert combined["authors"] == ["样本作者甲", "样本作者乙"] and combined["categories"] == ["信息检索"]
            assert {paper["paper_id"] for paper in combined["related_papers"]} == {first, second}
            assert undated["published_at"] is None and undated["source"] == "图书馆研究通讯"
            assert "学习排序" in undated["matched_keywords"]
            assert check(base, "/recommendations") == cached

            assert request(base, f"/papers/{second}", method="DELETE")[0] == 204
            after_delete = check(base, "/recommendations")
            assert after_delete["updated_at"] == cached["updated_at"] and len(after_delete["items"]) == 1
            assert after_delete["items"][0]["related_papers"] == [{"paper_id": first, "title": "信息检索工程"}]
            assert "倒排索引" in after_delete["items"][0]["matched_keywords"]

            refreshed = check(base, "/recommendations/refresh", method="POST")
            assert refreshed.pop("new_count") == 0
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
