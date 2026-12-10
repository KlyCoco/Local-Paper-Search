import csv
import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from paper_search.database import Database
from paper_search.main import SEARCH_SYNONYMS, create_app
from paper_search.services.documents import Document, Location, Segment
from paper_search.services.export import export_csv
from paper_search.services.index import build_index
from paper_search.services.search import SearchFilters, SearchQuery, search
from paper_search.services.terms import TermAnalyzer


def _csv_bytes(rows: list[tuple[str, str, str, str, str]]) -> bytes:
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(("title", "authors", "year", "keywords", "abstract"))
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


class CrossLingualTermsAndStopWordsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analyzer = TermAnalyzer.from_file(SEARCH_SYNONYMS)

    def _search(self, documents: list[Document], **kwargs) -> dict:
        return search(build_index(documents, self.analyzer), SearchQuery(**kwargs))

    def test_new_bilingual_groups_recall_english_papers_and_keep_complete_phrases(self):
        documents = [
            Document(
                101, 1, "Hybrid Intelligence Teams",
                keywords=("Hybrid Intelligence",),
                abstract="A quality model for hybrid intelligence teams.",
                segments=(Segment("Human-AI collaboration in hybrid intelligence teams.", Location("pdf_page", 2)),),
                has_preview=True,
            ),
            Document(
                102, 1, "Dynamic Weighted Graph Neural Network Study",
                keywords=("dynamic weighted graph", "graph neural network"),
                abstract="This study introduces a dynamic weighted graph neural network for monitoring.",
                segments=(Segment("The dynamic weighted graph neural network handles sensor fault signals.", Location("pdf_page", 3)),),
                has_preview=True,
            ),
            Document(
                103, 1, "Bearing Fault Diagnosis via Graph Neural Networks",
                keywords=("Fault diagnosis", "Graph neural networks", "Graph embedding"),
                abstract="Adaptive graph embedding and GNNs for machine fault diagnosis.",
                segments=(Segment("We apply graph neural networks and graph embedding to fault diagnosis.", Location("pdf_page", 4)),),
                has_preview=True,
            ),
            Document(
                104, 1, "Hybrid Framework with Weighted Averaging",
                keywords=("Hybrid modeling",),
                abstract="A hybrid framework that uses weighted averaging on tabular benchmarks.",
                segments=(Segment("Results use weighted averaging inside a hybrid pipeline.", Location("pdf_page", 5)),),
                has_preview=True,
            ),
            Document(
                105, 1, "中文实验笔记",
                abstract="本文记录实验与对比过程，并用图表总结结果，未涉及英文图模型。",
                segments=(Segment("这是一篇中文记录，提到与、和、并、用、做以及并行计算方法。", Location("pdf_page", 1)),),
                has_preview=True,
            ),
        ]

        # 1. 图神经网络 recalls both English GNN papers, including overlapping "dynamic weighted graph neural network".
        gnn_res = self._search(documents, text="图神经网络", mode="fuzzy")
        self.assertEqual({item["paper_id"] for item in gnn_res["items"]}, {102, 103})

        # 2. Spoken query "图网络" + "故障诊断" puts fault-diagnosis GNN paper first and does NOT treat sensor fault as fault diagnosis.
        spoken = self._search(documents, text="我记得有一篇用图网络做故障诊断", mode="fuzzy")
        self.assertEqual([item["paper_id"] for item in spoken["items"]], [103, 102])
        self.assertNotIn(105, {item["paper_id"] for item in spoken["items"]})

        # Separate check: "故障诊断" alone does NOT match a document that only mentions "sensor fault".
        sensor_only = [Document(201, 1, "Sensor Fault Monitoring", abstract="Handling sensor fault in bridges.")]
        self.assertEqual(self._search(sensor_only, text="故障诊断", mode="fuzzy")["total"], 0)

        # 3. 混合 vs 混合智能: complete phrase "混合智能" matches only hybrid intelligence paper, not generic hybrid paper.
        mixed = self._search(documents, text="混合", mode="fuzzy")
        self.assertEqual({item["paper_id"] for item in mixed["items"]}, {101, 104})
        hybrid_intel = self._search(documents, text="混合智能", mode="fuzzy")
        self.assertEqual([item["paper_id"] for item in hybrid_intel["items"]], [101])
        self.assertEqual(hybrid_intel["items"][0]["page"], 2)

        # 4. 加权 vs 加权图: "加权图" matches only weighted graph paper, excluding incidental weighted averaging.
        weighted = self._search(documents, text="加权", mode="fuzzy")
        self.assertEqual({item["paper_id"] for item in weighted["items"]}, {102, 104})
        weighted_graph = self._search(documents, text="加权图", mode="fuzzy")
        self.assertEqual([item["paper_id"] for item in weighted_graph["items"]], [102])
        self.assertEqual(weighted_graph["items"][0]["page"], 3)

        # 5. 图嵌入 matches graph embedding paper with page location preserved.
        embed = self._search(documents, text="图嵌入", mode="fuzzy")
        self.assertEqual([item["paper_id"] for item in embed["items"]], [103])
        self.assertEqual(embed["items"][0]["page"], 4)

        # 6. Single character "图" matches only literal Chinese "图" (105) and does NOT expand to "graph" (102/103).
        single_char = self._search(documents, text="图", mode="fuzzy")
        self.assertEqual([item["paper_id"] for item in single_char["items"]], [105])

    def test_exact_mode_preserves_subtokens_overlapping_phrases_and_locations(self):
        documents = [
            Document(
                10, 1, "Dynamic Weighted Graph Neural Network",
                segments=(Segment("We evaluate a dynamic weighted graph neural network on page 6.", Location("pdf_page", 6)),),
                has_preview=True,
            ),
            Document(
                11, 1, "Hybrid Intelligence Overview",
                segments=(Segment("Modern hybrid intelligence systems require trust.", Location("pdf_page", 2)),),
                has_preview=True,
            ),
        ]

        # Standalone English subtokens inside compound phrases remain exact-searchable with original offsets & page.
        for word, expected_id, expected_page in (
            ("graph", 10, 6),
            ("weighted", 10, 6),
            ("hybrid", 11, 2),
        ):
            with self.subTest(exact_word=word):
                res = self._search(documents, text=word, mode="exact")
                self.assertEqual([item["paper_id"] for item in res["items"]], [expected_id])
                self.assertEqual(res["items"][0]["page"], expected_page)
                self.assertEqual([t.lower() for t in res["items"][0]["matched_terms"]], [word])

        # Overlapping compound phrases ("weighted graph" and "graph neural network") are both exact-searchable.
        for phrase in ("weighted graph", "graph neural network"):
            with self.subTest(exact_phrase=phrase):
                res = self._search(documents, text=phrase, mode="exact")
                self.assertEqual([item["paper_id"] for item in res["items"]], [10])
                self.assertEqual(res["items"][0]["page"], 6)
                self.assertIn(phrase, [t.lower() for t in res["items"][0]["matched_terms"]])

        # Exact mode does NOT expand Chinese synonym terms.
        self.assertEqual(self._search(documents, text="混合智能", mode="exact")["total"], 0)

    def test_fuzzy_stop_words_filter_conjunctions_preserve_compounds_and_keep_empty_filter_browse(self):
        documents = [
            Document(
                1, 1, "中文笔记",
                authors=("张三",),
                year=2025,
                keywords=("记录",),
                segments=(Segment("这里讨论方法与实现，以及和、并、用、做等常见连接词。", Location("pdf_page", 1)),),
            ),
            Document(
                2, 1, "高性能系统",
                authors=("李四",),
                year=2024,
                keywords=("计算",),
                segments=(Segment("该框架采用并行计算与并发控制来加速吞吐。", Location("pdf_page", 2)),),
            ),
        ]

        # Out-of-domain query containing standalone "与" must return 0 hits.
        self.assertEqual(
            self._search(documents, text="量子纠缠与超导量子比特纠错编码", mode="fuzzy")["total"],
            0,
        )

        # Meaningful compound words containing "并" remain searchable in fuzzy mode.
        parallel = self._search(documents, text="并行计算", mode="fuzzy")
        self.assertEqual([item["paper_id"] for item in parallel["items"]], [2])
        self.assertEqual(parallel["items"][0]["page"], 2)

        # Stop-word-only queries must return 0 hits, never falling back to full-library browse.
        for only_stop in ("与", "和", "并", "与 和 并", "用 做"):
            with self.subTest(only_stop=only_stop):
                self.assertEqual(self._search(documents, text=only_stop, mode="fuzzy")["total"], 0)
                self.assertEqual(
                    self._search(documents, text=only_stop, mode="fuzzy", filters=SearchFilters(year_from=2024))["total"],
                    0,
                )

        # Intentional empty query with filters continues to browse matching documents.
        by_author = self._search(documents, text="", mode="fuzzy", filters=SearchFilters(author="张三"))
        self.assertEqual([item["paper_id"] for item in by_author["items"]], [1])
        by_year = self._search(documents, text="   ", mode="fuzzy", filters=SearchFilters(year_from=2025))
        self.assertEqual([item["paper_id"] for item in by_year["items"]], [1])

    def test_official_api_csv_order_tag_filter_and_related_graph_boundaries(self):
        tmp = self.enterContext(TemporaryDirectory())
        db = Database(Path(tmp) / "cross_lingual.sqlite3")
        client = self.enterContext(TestClient(create_app(db), base_url="http://testserver/api/v1/"))

        upload = client.post(
            "papers/import",
            files={"files": ("synth.csv", _csv_bytes([
                ("Weighted Graph Study", "Alice", "2025", "Graph neural networks;weighted graph", "Dynamic weighted graph neural network."),
                ("Fault Diagnosis GNN", "Bob", "2025", "graph neural network;Fault diagnosis", "Adaptive GNN for machine fault diagnosis."),
                ("Hybrid Teams", "Carol", "2024", "Hybrid Intelligence", "Quality model for hybrid intelligence teams."),
                ("中文综述", "赵六", "2025", "笔记", "这是一篇包含与、和、并字的中文综述，支持并行计算。"),
            ]), "text/csv")},
        )
        self.assertEqual(upload.status_code, 200)
        p_wg, p_fd, p_hi, p_zh = [item["paper_id"] for item in upload.json()["items"]]

        # Fuzzy search and CSV export share exact ordering.
        for q, expected_first in (
            ("图神经网络", None),
            ("我记得有一篇用图网络做故障诊断", p_fd),
            ("加权图", p_wg),
            ("混合智能", p_hi),
            ("并行计算", p_zh),
        ):
            with self.subTest(query=q):
                res = client.get("search", params={"q": q, "mode": "fuzzy", "page_size": 100}).json()
                search_ids = [item["paper_id"] for item in res["items"]]
                exported = client.get("search/export", params={"q": q, "mode": "fuzzy"})
                self.assertEqual(exported.status_code, 200)
                csv_ids = [int(row["paper_id"]) for row in csv.DictReader(io.StringIO(exported.text))]
                self.assertEqual(search_ids, csv_ids)
                self.assertGreater(len(search_ids), 0)
                if expected_first is not None:
                    self.assertEqual(search_ids[0], expected_first)

        # Negative query returns 0 in both search and CSV export.
        neg = client.get("search", params={"q": "量子纠缠与超导量子比特纠错编码", "mode": "fuzzy"}).json()
        self.assertEqual(neg["total"], 0)

        # Complete keyword filter and related graph keep existing whole-tag rules (no Chinese synonym expansion).
        self.assertEqual(client.get("search", params={"keyword": "图神经网络"}).json()["total"], 0)
        kw_gnn = client.get("search", params={"keyword": "graph neural network"}).json()
        self.assertEqual({item["paper_id"] for item in kw_gnn["items"]}, {p_wg, p_fd})
        rel = client.get(f"papers/{p_wg}/related").json()
        self.assertEqual(
            rel["edges"],
            [{"source": p_wg, "target": p_fd, "weight": 1, "shared_keywords": ["Graph neural networks"]}],
        )


if __name__ == "__main__":
    unittest.main()
