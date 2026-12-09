import math
import unittest
from pathlib import Path

from paper_search.services.documents import Document, Location, Segment, load_samples
from paper_search.services.index import build_index
from paper_search.services.search import InvalidSearchQuery, SearchFilters, SearchQuery, search
from paper_search.services.terms import TermAnalyzer

BACKEND = Path(__file__).resolve().parents[1]


class SearchServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analyzer = TermAnalyzer.from_file(BACKEND / "resources/synonyms.json")

    def search(self, documents, **arguments):
        return search(build_index(documents, self.analyzer), SearchQuery(**arguments))

    def test_exact_score_and_ties(self):
        documents = [
            Document(3, 1, "样例", segments=(Segment("队列"),)),
            Document(1, 1, "队列"),
            Document(2, 1, "样例", segments=(Segment("队列"),)),
            Document(4, 1, "算法"),
        ]
        hits = self.search(documents, text="队列", mode="exact")["items"]
        self.assertEqual([hit["paper_id"] for hit in hits], [1, 2, 3])
        idf = math.log(5 / 4) + 1
        self.assertAlmostEqual(hits[0]["score"], 3 * idf)
        self.assertAlmostEqual(hits[1]["score"], idf)

    def test_exact_intersection_fuzzy_synonyms_and_positions(self):
        documents = [
            Document(1, 2, "课件", keywords=("倒排索引",), segments=(
                Segment("另一个主题。", Location("pdf_page", 7)),
                Segment("倒排索引定位词项。 次要句。", Location("pdf_page", 8)),
            ), has_preview=True),
            Document(2, 1, "课件", segments=(Segment("按词反查示例。"),)),
            Document(3, 1, "样例", segments=(Segment("倒排索引。"),)),
        ]
        result = self.search(documents, text="倒排索引 课件", mode="exact")
        self.assertEqual(result["total"], 1)
        item = result["items"][0]
        self.assertEqual((item["snippet"], item["matched_terms"]), ("倒排索引定位词项。", ["倒排索引", "课件"]))
        self.assertEqual(item["location"], {"kind": "pdf_page", "number": 8})
        self.assertEqual(item["preview_url"], "/api/v1/papers/1/versions/2/preview?page=8")
        fuzzy = self.search(documents, text="好像是按词反查文章的课件")
        self.assertEqual({hit["paper_id"] for hit in fuzzy["items"]}, {1, 2, 3})

    def test_filter_pagination_and_empty_text(self):
        documents = [
            Document(1, 1, "甲", ("陈一",), 2024, ("队列",)),
            Document(2, 1, "乙", ("陈一",), 2025, ("队列",)),
            Document(3, 1, "丙", ("陈一",), None, ("队列",)),
            Document(4, 1, "丁", ("陈二",), 2025, ("队列扩展",)),
        ]
        filters = SearchFilters("队列", " 陈一 ", 2024, 2025)
        second = self.search(documents, text="  ", filters=filters, page=2, page_size=1)
        self.assertEqual((second["total"], second["items"][0]["paper_id"]), (2, 2))
        self.assertEqual(second["items"][0]["score"], 0)
        self.assertEqual(self.search(documents, filters=filters, page=3, page_size=1)["items"], [])
        self.assertEqual(self.search(documents, filters=SearchFilters(year_to=2024))["total"], 1)
        self.assertEqual(self.search(documents, filters=SearchFilters(year_from=2025))["total"], 2)
        self.assertEqual(self.search(documents, filters=SearchFilters(author="陈"))["total"], 0)
        self.assertEqual(self.search(documents, text="！！！")["total"], 0)
        with self.assertRaises(InvalidSearchQuery):
            SearchFilters(year_from=2025, year_to=2024)

    def test_preserves_raw_spelling_and_location_without_inventing_preview(self):
        for kind in ("slide", "preview_page", "record"):
            with self.subTest(kind=kind):
                document = Document(1, 1, "标题", segments=(Segment("本段使用 ＦＩＦＯ。", Location(kind, 3)),))
                item = self.search([document], text="FIFO", mode="exact")["items"][0]
                self.assertEqual(item["matched_terms"], ["ＦＩＦＯ"])
                self.assertEqual(item["location"], {"kind": kind, "number": 3})
                self.assertEqual(item["page"], None if kind == "record" else 3)
                self.assertIsNone(item["preview_url"])
        record = Document(2, 1, "队列", record_number=2)
        item = self.search([record], text="队列")["items"][0]
        self.assertEqual(item["location"], {"kind": "record", "number": 2})
        self.assertEqual(item["snippet"], "队列")

    def test_sample_query(self):
        sample = load_samples(BACKEND / "tests/fixtures/papers_300.json")
        result = self.search(sample, text="按词反查", mode="fuzzy", filters=SearchFilters(year_from=2024))
        self.assertGreater(result["total"], 1)
        self.assertIn("倒排索引", result["items"][0]["matched_terms"])
        self.assertIsNone(result["items"][0]["location"])
