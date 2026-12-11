import io
import unittest
import zipfile

from fastapi import FastAPI
from fastapi.testclient import TestClient

from paper_search.api.stats import create_stats_router
from paper_search.services.stats_report import _year_rows


def document(paper_id, year, terms, authors=("作者甲",), abstract="摘要", file_type="pdf",
             origin="original"):
    return {
        "paper_id": paper_id,
        "title": f"馆藏文献 {paper_id}",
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
    document(3, 2021, ("语言模型",), ("作者丙",), abstract="", file_type="docx"),
    document(4, None, ("机器学习",), (), origin="generated", file_type="pdf"),
]


class FakeDatabase:
    def __init__(self, documents):
        self.documents = documents

    def stats_documents(self):
        return self.documents


def client_for(documents):
    app = FastAPI()
    app.include_router(create_stats_router(FakeDatabase(documents)), prefix="/api/v1")
    return TestClient(app)


class StatsApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = client_for(DOCUMENTS)

    def test_stats_contract_keeps_existing_fields_and_adds_analysis(self):
        response = self.client.get("/api/v1/stats")
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["total"], 4)
        self.assertEqual(result["hot_keywords"][0]["count"], 2)
        self.assertEqual({row["keyword"] for row in result["hot_keywords"][:2]},
                         {"信息检索", "倒排索引"})
        self.assertEqual(result["authors"][0], {"author": "作者甲", "count": 2})
        self.assertEqual(len(result["authors"]), 3)
        self.assertEqual(result["year_coverage"], {"known": 3, "unknown": 1, "total": 4})
        self.assertEqual(result["metadata_quality"]["complete"], 2)
        self.assertEqual(result["metadata_quality"]["complete_rate"], 0.5)
        self.assertIn("insights", result)
        self.assertIn("theme_associations", result)
        self.assertIn("keyword_network", result)
        self.assertIn("keyword_sources", result)

    def test_csv_export_keeps_the_original_three_column_contract(self):
        response = self.client.get("/api/v1/stats/export")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["content-type"].startswith("text/csv"))
        lines = response.text.splitlines()
        self.assertEqual(lines[0], "metric,label,count")
        self.assertIn("hot_keywords,倒排索引,2", lines)
        self.assertIn("authors,作者甲,2", lines)
        self.assertIn("yearly,2020,2", lines)

    def test_xlsx_report_has_exactly_four_sheets_and_four_native_charts(self):
        response = self.client.get("/api/v1/stats/report.xlsx")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"],
                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        disposition = response.headers["content-disposition"]
        self.assertIn('filename="stats-analysis-report.xlsx"', disposition)
        self.assertIn("filename*=UTF-8''", disposition)

        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            names = archive.namelist()
            sheets = sorted(name for name in names if name.startswith("xl/worksheets/sheet"))
            charts = sorted(name for name in names if name.startswith("xl/charts/chart"))
            workbook = archive.read("xl/workbook.xml").decode("utf-8")
        self.assertEqual(len(sheets), 4)
        self.assertEqual(len(charts), 4)
        for expected in ("01 馆藏分析总览", "02 研究热点分析", "03 文献分布分析", "04 作者统计"):
            self.assertIn(f'name="{expected}"', workbook)

    def test_empty_collection_still_exports_a_guarded_workbook(self):
        with client_for([]) as client:
            stats = client.get("/api/v1/stats").json()
        self.assertEqual(stats["total"], 0)
        self.assertEqual(stats["year_coverage"], {"known": 0, "unknown": 0, "total": 0})
        self.assertIn("没有有效馆藏", stats["insights"]["directions"]["fact"])
        with client_for([]) as client:
            response = client.get("/api/v1/stats/report.xlsx")
        self.assertEqual(response.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            self.assertEqual(len([name for name in archive.namelist()
                                  if name.startswith("xl/worksheets/sheet")]), 4)


class YearRowsTests(unittest.TestCase):
    def test_fills_small_gaps_and_keeps_unknown_years_out_of_the_series(self):
        rows, filled = _year_rows([{"year": 2020, "count": 1}, {"year": 2022, "count": 2}])
        self.assertTrue(filled)
        self.assertEqual(rows, [{"year": 2020, "count": 1},
                                {"year": 2021, "count": 0},
                                {"year": 2022, "count": 2}])

    def test_very_long_spans_do_not_generate_centuries_of_zero_rows(self):
        rows, filled = _year_rows([{"year": 1900, "count": 1}, {"year": 2025, "count": 1}])
        self.assertFalse(filled)
        self.assertEqual(rows, [{"year": 1900, "count": 1}, {"year": 2025, "count": 1}])

    def test_empty_years_return_an_empty_series(self):
        self.assertEqual(_year_rows([]), ([], False))


if __name__ == "__main__":
    unittest.main()
