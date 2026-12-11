import os
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from paper_search.database import Database
from paper_search.errors import LibraryError
from paper_search.services.recommendations import Recommendations
from paper_search.services.rss import Feed
from paper_search.services.terms import TermAnalyzer


class FeedHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.requests += 1
        response = self.server.response
        if response is None:
            self.send_error(503)
            return
        items = "".join(
            f"<item><title>{title}</title><link>https://arxiv.org/{link}</link>"
            f"<pubDate>Wed, 09 Dec 2026 03:00:00 GMT</pubDate></item>"
            for title, link in response
        )
        data = f"<rss version='2.0'><channel><title>Controlled feed</title>{items}</channel></rss>".encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/rss+xml")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_args):
        pass


class RssRefreshTests(unittest.TestCase):
    def test_counts_identity_changes_over_http_and_preserves_cache_on_failure(self):
        with TemporaryDirectory() as directory, ThreadingHTTPServer(("127.0.0.1", 0), FeedHandler) as server:
            server.requests = 0
            original = ("Numerical methods", "abs/2612.00001v1")
            server.response = [original]
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                database = Database(Path(directory) / "library.sqlite3")
                database.initialize()
                recommendations = Recommendations(database, TermAnalyzer({}))
                feed = Feed(f"http://127.0.0.1:{server.server_port}/feed")
                with patch("paper_search.services.recommendations.configured_feeds", return_value=[feed]), \
                        patch.dict(os.environ, {"NO_PROXY": "127.0.0.1"}):
                    first = recommendations.refresh()
                    self.assertEqual((first["new_count"], first["fetched_count"]), (1, 1))
                    self.assertEqual(recommendations.refresh()["new_count"], 0)
                    added = ("Bibliographic indexing", "abs/2612.00002")
                    server.response = [original, added]
                    self.assertEqual(recommendations.refresh()["new_count"], 1)
                    version = ("Revised numerical methods", "pdf/2612.00001v2.pdf")
                    server.response = [original, added, version]
                    latest = recommendations.refresh()
                    self.assertEqual((latest["new_count"], latest["fetched_count"]), (0, 2))
                    self.assertIn("Revised numerical methods", {item["title"] for item in latest["latest_items"]})

                    server.response = []
                    empty = recommendations.refresh()
                    self.assertEqual((empty["new_count"], empty["fetched_count"], empty["no_new_items"]), (0, 2, True))
                    self.assertGreater(empty["updated_at"], first["updated_at"])
                    server.response = None
                    with self.assertRaises(LibraryError):
                        recommendations.refresh()
                    cached = recommendations.read()
                    self.assertEqual(cached["updated_at"], empty["updated_at"])
                    self.assertEqual(cached["latest_items"], latest["latest_items"])
                    self.assertEqual(server.requests, 6)
            finally:
                server.shutdown()
                thread.join()
