import unittest

from paper_search.services.stats_analysis import (
    collection_insights,
    metadata_quality,
    theme_associations,
)


def document(paper_id, year, terms, authors=("作者甲",), abstract="摘要", file_type="pdf",
             origin="original"):
    return {
        "paper_id": paper_id,
        "title": f"文献 {paper_id}",
        "authors": list(authors),
        "year": year,
        "file_type": file_type,
        "intake_year": "2026",
        "abstract": abstract,
        "keyword_origin": origin,
        "terms": {term: term for term in terms},
    }


DOCUMENTS = [
    document(1, 2020, ("信息检索", "倒排索引"), ("作者甲", "作者乙")),
    document(2, 2020, ("信息检索", "倒排索引"), ("作者甲",)),
    document(3, 2021, ("语言模型",), ("作者丙",), abstract=""),
    document(4, None, ("机器学习",), (), origin="generated"),
]
PAPER_KEYWORDS = [{term for term in item["terms"]} for item in DOCUMENTS]
LINKS = [{"source": "信息检索", "target": "倒排索引", "count": 2},
         {"source": "信息检索", "target": "语言模型", "count": 0}]


class MetadataQualityTests(unittest.TestCase):
    def test_counts_missing_fields_and_strictly_complete_documents(self):
        quality = metadata_quality(DOCUMENTS)
        self.assertEqual(quality["total"], 4)
        self.assertEqual(quality["complete"], 2)
        self.assertEqual(quality["complete_rate"], 0.5)
        missing = {item["field"]: item["missing"] for item in quality["missing_fields"]}
        self.assertEqual(missing, {"year": 1, "keywords": 0, "authors": 1, "abstract": 1})
        by_field = {item["field"]: item for item in quality["missing_fields"]}
        self.assertEqual(by_field["year"]["present"], 3)
        self.assertAlmostEqual(by_field["year"]["coverage"], 0.75)

    def test_empty_collection_has_zero_rates_without_division_errors(self):
        quality = metadata_quality([])
        self.assertEqual(quality["complete_rate"], 0.0)
        self.assertTrue(all(item["coverage"] == 0 for item in quality["missing_fields"]))


class AssociationTests(unittest.TestCase):
    def test_attaches_union_share_and_evidence_papers(self):
        associations = theme_associations(DOCUMENTS, PAPER_KEYWORDS, LINKS)
        strongest = associations[0]
        self.assertEqual((strongest["source"], strongest["target"]), ("信息检索", "倒排索引"))
        self.assertEqual(strongest["count"], 2)
        self.assertEqual(strongest["union_count"], 2)
        self.assertEqual(strongest["share"], 1.0)
        self.assertEqual([paper["paper_id"] for paper in strongest["papers"]], [2, 1])

    def test_does_not_report_zero_strength_pairs(self):
        associations = theme_associations(DOCUMENTS, PAPER_KEYWORDS, LINKS)
        self.assertEqual(len(associations), 1)


class InsightTests(unittest.TestCase):
    def setUp(self):
        self.quality = metadata_quality(DOCUMENTS)
        self.associations = theme_associations(DOCUMENTS, PAPER_KEYWORDS, LINKS)
        self.hot_keywords = [{"keyword": "信息检索", "count": 2},
                             {"keyword": "倒排索引", "count": 2},
                             {"keyword": "语言模型", "count": 1}]
        self.insights = collection_insights(4, self.hot_keywords, self.quality, self.associations)

    def test_has_three_required_areas_with_fact_interpretation_action(self):
        for key in ("directions", "associations", "quality"):
            area = self.insights[key]
            self.assertTrue(area["fact"])
            self.assertTrue(area["interpretation"])
            self.assertTrue(area["action"])
        self.assertEqual([self.insights[key]["title"] for key in
                          ("directions", "associations", "quality")],
                         ["核心研究方向", "主题关联发现", "馆藏质量诊断"])

    def test_sample_note_is_small_sample_and_avoids_causal_claims(self):
        self.assertTrue(self.insights["small_sample"])
        self.assertIn("样本量较小", self.insights["sample_note"])
        self.assertIn("不代表学科总体", self.insights["sample_note"])
        self.assertIn("不作因果", self.insights["sample_note"])
        self.assertIn("不能解释为因果", self.insights["associations"]["interpretation"])
        self.assertIn("仅涉及 2 篇", self.insights["associations"]["interpretation"])

    def test_direction_and_quality_interpretation_follow_the_data(self):
        self.assertIn("覆盖 2/4 篇（50.0%）", self.insights["directions"]["fact"])
        self.assertIn("稳定性有限", self.insights["directions"]["interpretation"])
        self.assertIn("2/4 篇（50.0%）", self.insights["quality"]["fact"])
        self.assertIn("发表年份缺失 1 篇", self.insights["quality"]["interpretation"])
        self.assertIn("发表年份（1 篇）", self.insights["quality"]["action"])

    def test_no_keywords_produces_an_explicit_data_gap(self):
        direction = collection_insights(2, [], self.quality, [])["directions"]
        self.assertIn("没有可统计的关键词", direction["fact"])
        self.assertIn("补全关键词", direction["action"])

    def test_empty_collection_produces_guarded_facts(self):
        empty_quality = metadata_quality([])
        insights = collection_insights(0, [], empty_quality, [])
        for key in ("directions", "associations", "quality"):
            self.assertIn("没有有效馆藏", insights[key]["fact"])
        self.assertIn("暂无有效馆藏", insights["sample_note"])


if __name__ == "__main__":
    unittest.main()
