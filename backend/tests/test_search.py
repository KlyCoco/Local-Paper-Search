import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from paper_search.database import Database
from paper_search.main import SEARCH_SYNONYMS, create_app
from paper_search.services.documents import Document
from paper_search.services.importer import Importer
from paper_search.services.index import build_index
from paper_search.services.related import related_papers
from paper_search.services.terms import TermAnalyzer


class SQLiteSearchRoutesTests(unittest.TestCase):
    def test_each_search_route_is_registered_once(self):
        methods_by_path = Counter()
        for route in create_app().routes:
            # Newer FastAPI versions retain nested router contexts instead of flattening routes.
            contexts = route.effective_route_contexts() if hasattr(route, "effective_route_contexts") else (route,)
            for context in contexts:
                if "GET" in (context.methods or ()):
                    methods_by_path[context.path] += 1

        self.assertEqual(methods_by_path["/api/v1/search"], 1)
        self.assertEqual(methods_by_path["/api/v1/search/export"], 1)

    def test_related_updates_after_metadata_patch_and_distinguishes_empty_states(self):
        analyzer = TermAnalyzer.from_file(SEARCH_SYNONYMS)
        with TemporaryDirectory(prefix="related-patch-") as tmp:
            database = Database(Path(tmp) / "library.sqlite3")
            database.initialize()
            importer = Importer(database)
            csv_bytes = (
                "title,authors,year,keywords,abstract\n"
                "Explainable AI Paper,Alice,2025,,Study on XAI\n"
                "Hybrid Intelligence Paper,Bob,2026,,Study on hybrid intelligence\n"
            ).encode("utf-8")
            items = importer.upload("temp.csv", csv_bytes)
            paper_a, paper_b = items[0]["paper_id"], items[1]["paper_id"]

            def read_related(paper_id: int) -> dict:
                index = build_index((Document.from_record(r) for r in database.search_records()), analyzer)
                return related_papers(index, paper_id)

            # Initially neither paper has keywords
            self.assertEqual(read_related(paper_a)["edges"], [])
            self.assertEqual(read_related(paper_a)["center_keywords"], [])
            self.assertEqual(read_related(paper_b)["center_keywords"], [])

            # Add keyword to paper A only -> has keywords, but no shared neighbor yet
            database.patch_metadata(paper_a, {"keywords": ["Explainable AI"]})
            rel_a = read_related(paper_a)
            self.assertEqual(rel_a["edges"], [])
            self.assertEqual(rel_a["center_keywords"], ["Explainable AI"])
            self.assertEqual(read_related(paper_b)["center_keywords"], [])

            # Add same keyword to paper B -> both appear in each other's related graph
            database.patch_metadata(paper_b, {"keywords": ["Explainable AI", "Hybrid Intelligence"]})
            rel_a = read_related(paper_a)
            rel_b = read_related(paper_b)
            self.assertEqual(
                rel_a["edges"],
                [{"source": paper_a, "target": paper_b, "weight": 1, "shared_keywords": ["Explainable AI"]}],
            )
            self.assertEqual(
                rel_b["edges"],
                [{"source": paper_b, "target": paper_a, "weight": 1, "shared_keywords": ["Explainable AI"]}],
            )

            # Remove shared keyword from paper B -> edge disappears for both
            database.patch_metadata(paper_b, {"keywords": ["Hybrid Intelligence"]})
            rel_a = read_related(paper_a)
            rel_b = read_related(paper_b)
            self.assertEqual(rel_a["edges"], [])
            self.assertEqual(rel_a["center_keywords"], ["Explainable AI"])
            self.assertEqual(rel_b["edges"], [])
            self.assertEqual(rel_b["center_keywords"], ["Hybrid Intelligence"])


if __name__ == "__main__":
    unittest.main()
