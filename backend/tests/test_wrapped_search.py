import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf

from paper_search.database import Database
from paper_search.services.documents import Document, Location, Segment
from paper_search.services.importer import Importer
from paper_search.services.index import build_index
from paper_search.services.search import SearchQuery, search
from paper_search.services.terms import TermAnalyzer

BACKEND = Path(__file__).resolve().parents[1]


def make_pdf(pages: list[str]) -> bytes:
    with pymupdf.open() as document:
        for body in pages:
            page = document.new_page()
            page.insert_text((72, 90), body, fontsize=14)
        return document.tobytes()


class WrappedPhraseSearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analyzer = TermAnalyzer.from_file(BACKEND / "resources/synonyms.json")

    def run_search(self, documents, **kwargs):
        return search(build_index(documents, self.analyzer), SearchQuery(**kwargs))

    def test_same_page_wrapped_phrase_matches_english_and_chinese_fuzzy(self):
        with TemporaryDirectory(prefix="neon0006-pdf-") as tmp:
            root = Path(tmp)
            folder = root / "docs"
            folder.mkdir()
            pdf_path = folder / "wrapped_hybrid.pdf"
            pdf_path.write_bytes(
                make_pdf(
                    [
                        "Page One Overview\nThis opening section introduces experimental setup.",
                        "In complex decision tasks, teams benefit from hybrid\n"
                        "intelligence across diverse human and AI roles.\n"
                        "A follow-up sentence discusses latency metrics.",
                    ]
                )
            )
            db = Database(root / "library.sqlite3")
            db.initialize()
            bound = db.bind_folder(folder)
            result = Importer(db).managed(bound["folder_id"], ["wrapped_hybrid.pdf"])
            self.assertEqual(result[0]["status"], "imported")
            paper_id = result[0]["paper_id"]

            records = db.search_records()
            docs = [Document.from_record(r) for r in records]

            # Single word still matches page 2
            single = self.run_search(docs, text="hybrid", mode="exact")
            self.assertEqual(single["total"], 1)
            self.assertEqual(single["items"][0]["page"], 2)

            # Full English phrase (exact and fuzzy) matches page 2 with wrapped snippet & clean matched_terms
            for mode in ("exact", "fuzzy"):
                with self.subTest(query="hybrid intelligence", mode=mode):
                    hit_res = self.run_search(docs, text="hybrid intelligence", mode=mode)
                    self.assertEqual(hit_res["total"], 1)
                    item = hit_res["items"][0]
                    self.assertEqual(item["paper_id"], paper_id)
                    self.assertEqual(item["version"], 1)
                    self.assertEqual(item["page"], 2)
                    self.assertEqual(item["location"], {"kind": "pdf_page", "number": 2})
                    self.assertEqual(
                        item["preview_url"],
                        f"/api/v1/papers/{paper_id}/versions/1/preview?page=2",
                    )
                    self.assertIn("hybrid intelligence", item["matched_terms"])
                    self.assertIn("hybrid\nintelligence", item["snippet"])
                    self.assertNotIn("latency metrics", item["snippet"])

            self.assertEqual(self.run_search(docs, text="混合智能", mode="exact")["total"], 0)

            # Chinese fuzzy query & natural impression query match page 2
            for zh_query in ("混合智能", "我记得有篇讲混合智能的论文"):
                with self.subTest(query=zh_query):
                    zh_res = self.run_search(docs, text=zh_query, mode="fuzzy")
                    self.assertEqual(zh_res["total"], 1)
                    item = zh_res["items"][0]
                    self.assertEqual(item["page"], 2)
                    self.assertEqual(item["location"], {"kind": "pdf_page", "number": 2})
                    self.assertIn("hybrid intelligence", item["matched_terms"])
                    self.assertIn("hybrid\nintelligence", item["snippet"])
                    self.assertGreater(item["score"], 0)

    def test_does_not_stitch_phrase_across_pages_fields_papers_or_paragraphs(self):
        # 1. Across different pages of the same paper
        cross_page = Document(
            1, 1, "Cross Page Study",
            segments=(
                Segment("Page one concludes with hybrid", Location("pdf_page", 1)),
                Segment("intelligence appears at the top of page two.", Location("pdf_page", 2)),
            ),
            has_preview=True,
        )
        # 2. Across different fields (title -> abstract, abstract -> body, separate keywords)
        cross_field_title_abs = Document(
            2, 1, "Design of hybrid",
            abstract="intelligence is studied in abstract.",
            segments=(Segment("Unrelated body text.", Location("pdf_page", 1)),),
        )
        cross_field_abs_body = Document(
            3, 1, "Field Boundary Study",
            abstract="Summary ends with hybrid",
            segments=(Segment("intelligence starts page one.", Location("pdf_page", 1)),),
        )
        cross_keywords = Document(
            4, 1, "Keyword Split Study",
            keywords=("hybrid", "intelligence"),
        )
        # 3. Across different papers
        paper_a = Document(5, 1, "Paper A", segments=(Segment("Only hybrid here.", Location("pdf_page", 1)),))
        paper_b = Document(6, 1, "Paper B", segments=(Segment("Only intelligence here.", Location("pdf_page", 1)),))
        # 4. Across blank-line paragraph break or sentence punctuation on same page
        paragraph_break = Document(
            7, 1, "Paragraph Break Study",
            segments=(Segment("Paragraph one ends with hybrid\n\nintelligence starts paragraph two.", Location("pdf_page", 1)),),
        )
        sentence_break = Document(
            8, 1, "Sentence Break Study",
            segments=(Segment("Sentence ends with hybrid.\nintelligence starts next sentence.", Location("pdf_page", 1)),),
        )

        docs = [
            cross_page, cross_field_title_abs, cross_field_abs_body, cross_keywords,
            paper_a, paper_b, paragraph_break, sentence_break,
        ]
        for query, mode in [
            ("hybrid intelligence", "exact"),
            ("hybrid intelligence", "fuzzy"),
            ("混合智能", "fuzzy"),
        ]:
            with self.subTest(query=query, mode=mode):
                res = self.run_search(docs, text=query, mode=mode)
                self.assertEqual(res["total"], 0, res)

    def test_preserves_existing_english_hyphenation_cases(self):
        docs = [
            Document(
                1, 1, "SELF-CONSISTENCY IMPROVES CHAIN OF THOUGHT",
                segments=(
                    Segment(
                        "Self-consistency improves chain-of-thought reasoning and next-token\nprediction in safety-critical tasks.",
                        Location("pdf_page", 2),
                    ),
                ),
                has_preview=True,
            ),
        ]
        self.assertEqual(self.run_search(docs, text="self-consistency", mode="exact")["total"], 1)
        self.assertEqual(self.run_search(docs, text="consistency", mode="exact")["total"], 1)
        self.assertEqual(self.run_search(docs, text="自一致性", mode="fuzzy")["total"], 1)
        self.assertEqual(self.run_search(docs, text="safety-critical", mode="exact")["total"], 1)
        self.assertEqual(self.run_search(docs, text="next-token prediction", mode="exact")["total"], 1)
        self.assertEqual(self.run_search(docs, text="下一词预测", mode="fuzzy")["total"], 1)
