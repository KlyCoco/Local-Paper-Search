import unittest
from pathlib import Path

from paper_search.services.documents import Document, Location, Segment, load_samples
from paper_search.services.index import build_index
from paper_search.services.terms import TermAnalyzer

BACKEND = Path(__file__).resolve().parents[1]


class IndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analyzer = TermAnalyzer.from_file(BACKEND / "resources/synonyms.json")

    def test_indices_fields_and_original_offsets(self):
        source = "Ａ　ＴＦ－ＩＤＦ，FIFO！inverted　index，Straße"
        tokens = self.analyzer.tokenize(source)
        self.assertEqual(
            [(token.term, source[token.start:token.end]) for token in tokens],
            [("a", "Ａ"), ("tf-idf", "ＴＦ－ＩＤＦ"), ("fifo", "FIFO"),
             ("inverted index", "inverted　index"), ("strasse", "Straße")],
        )
        index = build_index([
            Document(3, 1, "其他"),
            Document(2, 1, "示例", segments=(Segment("队列，队列。"),)),
            Document(1, 2, "队列", authors=(" Alice ",), keywords=("先进先出",)),
        ], self.analyzer)
        rows = list(index.postings["队列"])
        self.assertEqual([(row.paper_id, dict(row.field_counts)) for row in rows],
                         [(1, {"title": 1}), (2, {"body": 2})])
        self.assertEqual(len(index.postings["队列"]), 2)
        self.assertEqual(index.authors["alice"], {1})
        self.assertEqual(index.keywords["先进先出"], {1})
        self.assertEqual([(hit.start, hit.end) for hit in rows[1].occurrences], [(0, 2), (3, 5)])

    def test_legacy_and_current_samples(self):
        for count in (30, 300):
            with self.subTest(count=count):
                docs = load_samples(BACKEND / f"tests/fixtures/papers_{count}.json")
                index = build_index(docs, self.analyzer)
                self.assertEqual(len(index.documents), count)
                self.assertTrue(all(d.version == 1 and d.segments[0].location is None for d in docs))

    def test_formal_records_and_invalid_inputs(self):
        data = {"paper_id": 1, "version": 2, "title": "课件", "text_segments": [
            {"text": "正文", "page": 8, "location": {"kind": "pdf_page", "number": 8}},
        ]}
        document = Document.from_record(data)
        self.assertEqual(document.segments[0].location, Location("pdf_page", 8))
        with self.assertRaisesRegex(ValueError, "重复"):
            build_index([document, document], self.analyzer)
        data["text_segments"][0]["page"] = 7
        with self.assertRaisesRegex(ValueError, "不一致"):
            Document.from_record(data)

    def test_exact_keeps_original_terms_and_fuzzy_expands_both_ways(self):
        self.assertEqual(self.analyzer.query_weights("按词反查", "exact"), {"按词反查": 1.0})
        self.assertEqual(self.analyzer.query_weights("好像是按词反查的", "fuzzy")["倒排索引"], 0.5)
        self.assertEqual(self.analyzer.query_weights("队列 FIFO", "fuzzy")["fifo"], 1.0)
        self.assertEqual(self.analyzer.query_weights("倒排索引", "fuzzy")["按词反查"], 0.5)

    def test_document_subtokens_keep_english_phrase_and_hyphen_components(self):
        source = "Understanding Explainable AI and SELF-CONSISTENCY"
        tokens = self.analyzer.tokenize(source, include_subtokens=True)
        terms_and_raw = [(token.term, source[token.start:token.end]) for token in tokens]
        self.assertIn(("explainable ai", "Explainable AI"), terms_and_raw)
        self.assertIn(("explainable", "Explainable"), terms_and_raw)
        self.assertIn(("ai", "AI"), terms_and_raw)
        self.assertIn(("self-consistency", "SELF-CONSISTENCY"), terms_and_raw)
        self.assertIn(("self", "SELF"), terms_and_raw)
        self.assertIn(("consistency", "CONSISTENCY"), terms_and_raw)
