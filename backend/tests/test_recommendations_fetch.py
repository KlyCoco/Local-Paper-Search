"""RSS fetch, cache merge, refresh status, and recommendation evidence."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from paper_search.database import Database
from paper_search.main import create_app
from paper_search.services.recommendations import deduplicate, rank_articles
from paper_search.services.rss import Article, FeedError
from paper_search.services.terms import TermAnalyzer

FETCH = "paper_search.services.recommendations.fetch_articles"
FEED_A = "https://feeds.example/alpha.xml"
FEED_B = "https://feeds.example/beta.xml"


def article(title="Retrieval Augmented Generation", url="https://arxiv.org/abs/2401.00001",
            feed_url=FEED_A, channel="cs.IR 信息检索"):
    return Article(
        title, url, "arXiv", "2026-12-10T10:00:00Z",
        "Retrieval augmented generation improves document grounded question answering.",
        ("A. Author",), ("cs.IR",), feed_url, channel,
    )


class RecommendationFetchTests(unittest.TestCase):
    def setUp(self):
        work = Path(self.enterContext(TemporaryDirectory()))
        self.db = Database(work / "library.sqlite3")
        self.client = self.enterContext(TestClient(create_app(self.db), base_url="http://testserver/api/v1/"))

    def settings(self, feeds, interests=()):
        response = self.client.put("recommendations/settings", json={"interests": list(interests), "feeds": feeds})
        response.raise_for_status()
        return response.json()

    def test_partial_failure_dedupes_and_preserves_cache(self):
        self.settings([
            {"url": FEED_A, "name": "alpha", "platform": "arXiv", "channel": "cs.IR 信息检索", "enabled": True},
            {"url": FEED_B, "name": "beta", "platform": "arXiv", "channel": "cs.CL 计算语言学", "enabled": True},
        ])

        def fetch(feed):
            if feed.url == FEED_B:
                raise FeedError("beta 订阅源连接失败，请检查网络或代理")
            return [article()]

        with patch(FETCH, side_effect=fetch):
            first = self.client.post("recommendations/fetch").json()
        self.assertEqual(first["status"], "partial")
        self.assertEqual([first["new_count"], first["candidate_count"], first["feed_ok"], first["feed_failed"]],
                         [1, 1, 1, 1])
        self.assertIn("beta", first["error"])

        with patch(FETCH, return_value=[article()]):
            second = self.client.post("recommendations/fetch").json()
        self.assertEqual([second["status"], second["new_count"], second["candidate_count"]],
                         ["success", 0, 1])

        listing = self.client.get("recommendations").json()
        self.assertEqual(listing["candidate_count"], 1)
        self.assertEqual(listing["last_fetch"]["new_count"], 0)
        self.assertEqual(listing["feed_summary"]["enabled_channels"], 2)
        self.assertEqual([item["title"] for item in listing["items"]], ["Retrieval Augmented Generation"])
        self.assertEqual([item["title"] for item in listing["latest_items"]], ["Retrieval Augmented Generation"])

        with patch(FETCH, side_effect=FeedError("全部订阅源连接失败")):
            failed = self.client.post("recommendations/fetch").json()
        self.assertEqual(failed["status"], "failed")
        self.assertTrue(failed["from_cache"])
        self.assertEqual(failed["candidate_count"], 1)
        cached = self.client.get("recommendations").json()
        self.assertEqual(cached["candidate_count"], 1)
        self.assertEqual(cached["updated_at"], second["updated_at"])
        self.assertEqual(cached["last_fetch"]["status"], "failed")

    def test_disabled_feed_cache_is_retained_but_not_counted_as_active(self):
        self.settings([
            {"url": FEED_A, "name": "alpha", "platform": "arXiv", "channel": "cs.IR 信息检索", "enabled": True},
            {"url": FEED_B, "name": "beta", "platform": "arXiv", "channel": "cs.CL 计算语言学", "enabled": True},
        ])
        alpha = article()
        beta = article("Beta retrieval study", "https://arxiv.org/abs/2401.00002", FEED_B, "cs.CL 计算语言学")
        with patch(FETCH, side_effect=lambda feed: [alpha] if feed.url == FEED_A else [beta]):
            first = self.client.post("recommendations/fetch").json()
        self.assertEqual([first["status"], first["candidate_count"]], ["success", 2])

        self.settings([
            {"url": FEED_A, "name": "alpha", "platform": "arXiv", "channel": "cs.IR 信息检索", "enabled": True},
            {"url": FEED_B, "name": "beta", "platform": "arXiv", "channel": "cs.CL 计算语言学", "enabled": False},
        ])
        with patch(FETCH, return_value=[alpha]):
            second = self.client.post("recommendations/fetch").json()
        self.assertEqual([second["candidate_count"], second["new_count"]], [1, 0])
        listing = self.client.get("recommendations").json()
        self.assertEqual(listing["candidate_count"], 1)

        # Re-enabling the channel exposes its retained cache without a network request.
        self.settings([
            {"url": FEED_A, "name": "alpha", "platform": "arXiv", "channel": "cs.IR 信息检索", "enabled": True},
            {"url": FEED_B, "name": "beta", "platform": "arXiv", "channel": "cs.CL 计算语言学", "enabled": True},
        ])
        restored = self.client.get("recommendations").json()
        self.assertEqual(restored["candidate_count"], 2)

    def test_cross_listed_article_moves_to_enabled_feed_after_its_channel_is_disabled(self):
        self.settings([
            {"url": FEED_A, "name": "alpha", "platform": "arXiv", "channel": "cs.IR 信息检索", "enabled": True},
            {"url": FEED_B, "name": "beta", "platform": "arXiv", "channel": "cs.CL 计算语言学", "enabled": True},
        ])
        shared_from_beta = article("Cross-listed paper", "https://arxiv.org/abs/2401.00009",
                                   FEED_B, "cs.CL 计算语言学")
        shared_from_alpha = article("Cross-listed paper", "https://arxiv.org/abs/2401.00009",
                                    FEED_A, "cs.IR 信息检索")
        with patch(FETCH, side_effect=lambda feed: [article()] if feed.url == FEED_A else [shared_from_beta]):
            first = self.client.post("recommendations/fetch").json()
        self.assertEqual([first["status"], first["candidate_count"]], ["success", 2])

        self.settings([
            {"url": FEED_A, "name": "alpha", "platform": "arXiv", "channel": "cs.IR 信息检索", "enabled": True},
            {"url": FEED_B, "name": "beta", "platform": "arXiv", "channel": "cs.CL 计算语言学", "enabled": False},
        ])
        with patch(FETCH, return_value=[article(), shared_from_alpha]):
            second = self.client.post("recommendations/fetch").json()
        self.assertEqual([second["status"], second["new_count"], second["candidate_count"]],
                         ["success", 0, 2])

        listing = self.client.get("recommendations").json()
        self.assertEqual(listing["candidate_count"], 2)
        self.assertEqual(listing["feed_counts"], {FEED_A: 2})
        shared = next(item for item in listing["items"] if item["title"] == "Cross-listed paper")
        self.assertEqual([shared["feed_url"], shared["channel"]], [FEED_A, "cs.IR 信息检索"])

    def test_no_feeds_and_feed_check(self):
        self.settings([])
        empty = self.client.post("recommendations/fetch").json()
        self.assertEqual(empty["status"], "no_feeds")
        self.assertEqual(empty["feed_total"], 0)

        with patch(FETCH, return_value=[article()]):
            checked = self.client.post("recommendations/feeds/check", json={
                "url": "https://rss.arxiv.org/rss/cs.AI", "name": "", "platform": "", "channel": "",
            })
        checked.raise_for_status()
        payload = checked.json()
        self.assertEqual(payload["article_count"], 1)
        self.assertEqual(payload["feed"]["platform"], "arXiv")
        self.assertEqual(payload["feed"]["channel"], "cs.AI")

        with patch(FETCH, side_effect=FeedError("连接失败")):
            invalid = self.client.post("recommendations/feeds/check", json={"url": FEED_A})
        self.assertEqual(invalid.status_code, 422)
        self.assertEqual(invalid.json()["error"]["code"], "feed_unavailable")

    def test_recommendation_evidence_uses_computed_matches(self):
        analyzer = TermAnalyzer({})
        papers = [{
            "paper_id": 7, "title": "Low-Rank Adaptation of Language Models",
            "abstract": "Low-rank adaptation reduces trainable parameters.",
            "keywords": ["LoRA", "low-rank adaptation"],
        }]
        local_candidate = article(
            "LoRA enables low-rank adaptation for language models",
            "https://arxiv.org/abs/2401.00002",
        )
        items = rank_articles([local_candidate], papers, analyzer)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["match_source"], "local_paper")
        self.assertIn("Low-Rank Adaptation of Language Models", items[0]["reason"])
        self.assertIn("LoRA", items[0]["matched_keywords"])
        self.assertEqual(items[0]["related_papers"][0]["paper_id"], 7)
        self.assertEqual(items[0]["related_evidence"][0]["paper_id"], 7)
        self.assertTrue(items[0]["evidence"]["shared_term_count"] > 0)

        interest_items = rank_articles(
            [article("Retrieval Augmented Generation", "https://arxiv.org/abs/2401.00003")],
            [], analyzer, ["retrieval augmented generation"],
        )
        self.assertEqual(len(interest_items), 1)
        self.assertEqual(interest_items[0]["match_source"], "interest")
        self.assertIn("手动设置的研究兴趣", interest_items[0]["reason"])
        self.assertEqual(interest_items[0]["related_papers"], [])

    def test_deduplicate_merges_arxiv_versions(self):
        old = article("Older title", "https://arxiv.org/abs/2401.00001v1")
        new = article("Newer title", "https://arxiv.org/pdf/2401.00001v2.pdf", channel="")
        merged = deduplicate([old, new])
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0].url, "https://arxiv.org/abs/2401.00001")
        self.assertEqual(merged[0].title, "Newer title")
        self.assertEqual(merged[0].channel, "cs.IR 信息检索")


if __name__ == "__main__":
    unittest.main()
