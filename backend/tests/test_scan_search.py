import importlib.util
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pymupdf

from paper_search.database import Database
from paper_search.errors import ImportFailure
from paper_search.services.documents import Document
from paper_search.services.extraction import extract_pdf, reread_scan_line
from paper_search.services.importer import Importer
from paper_search.services.index import build_index
from paper_search.services.search import search, SearchQuery
from paper_search.services.terms import TermAnalyzer

BACKEND = Path(__file__).resolve().parents[1]


def scanned_pdf(*, mixed=True):
    with pymupdf.open() as image, pymupdf.open() as document:
        image.new_page().insert_text((60, 72), "SCANNED ARCHIVE RECORD", fontsize=27)
        if mixed:
            document.new_page().insert_text((60, 72), "Opening remarks.")
        page = document.new_page()
        page.insert_image(page.rect, pixmap=image[0].get_pixmap(dpi=200))
        if mixed:
            document.new_page().insert_text((60, 72), "Closing statement.")
        return document.tobytes()


class ScanSearchTests(unittest.TestCase):
    def test_unavailable_ocr_preserves_pages_and_explains_failure(self):
        cases = [
            (patch.dict(os.environ, PAPER_SEARCH_OCR="off"), "OCR 已关闭"),
            (patch("paper_search.services.extraction.ocr_engine", side_effect=ImportFailure("缺少 OCR 依赖")),
             "缺少 OCR 依赖"),
        ]
        for context, reason in cases:
            with self.subTest(reason=reason), context, TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "scan.pdf").write_bytes(scanned_pdf())
                db = Database(root / "library.sqlite3")
                db.initialize()
                item, = Importer(db).managed(db.bind_folder(root)["folder_id"], ["scan.pdf"])
                self.assertEqual(item["status"], "imported")
                self.assertIn("第 2 页", item["message"])
                self.assertIn(reason, item["message"])
                record = Database(db.path).detail(item["paper_id"])
                self.assertEqual(record["page_warnings"], item["page_warnings"])
                self.assertEqual([s["page"] for s in record["text_segments"]], [1, 3])
                with self.assertRaisesRegex(ImportFailure, "整篇.*第 1 页.*" + reason):
                    extract_pdf(scanned_pdf(mixed=False), "pdf_page", ocr=True)

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "Optional OCR arrays unavailable")
    def test_line_retry_only_accepts_one_inserted_capital(self):
        import numpy as np

        crop = np.zeros((20, 100, 3), dtype=np.uint8)
        first = "DATA ARCHVE"
        for candidate, expected in (("DATA ARCHIVE", "DATA ARCHIVE"), ("DATA HIVE", first),
                                    ("DATS ARCHIVE", first), ("DATA ARCH1VE", first)):
            with self.subTest(candidate=candidate):
                self.assertEqual(reread_scan_line(first, crop, lambda _: ([[[], candidate, 1.0]], None)), expected)
        self.assertEqual(reread_scan_line(first, crop, lambda _: ([], None)), first)

    @unittest.skipUnless(importlib.util.find_spec("rapidocr_onnxruntime"), "RapidOCR unavailable")
    def test_real_scan_matches_whole_words_only(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, PAPER_SEARCH_OCR="auto"):
            root = Path(tmp)
            (root / "sample.pdf").write_bytes(scanned_pdf())
            db = Database(root / "library.sqlite3")
            db.initialize()
            item, = Importer(db).managed(db.bind_folder(root)["folder_id"], ["sample.pdf"])
            doc, = db.search_records()
            self.assertEqual(doc["text_segments"][1]["text"], "SCANNED ARCHIVE RECORD")
            analyzer = TermAnalyzer.from_file(BACKEND / "resources/synonyms.json")
            idx = build_index([Document.from_record(doc)], analyzer)
            for mode in ("exact", "fuzzy"):
                for word in ("SCANNED", "ARCHIVE", "RECORD", "CANNED", "SCANNEDARCHIVE"):
                    hits = search(idx, SearchQuery(text=word, mode=mode))["items"]
                    if word in ("CANNED", "SCANNEDARCHIVE"):
                        self.assertEqual(hits, [])
                    else:
                        hit, = hits
                        self.assertEqual(hit["location"], {"kind": "pdf_page", "number": 2})
                        self.assertEqual(hit["preview_url"], f"/api/v1/papers/{item['paper_id']}/versions/1/preview?page=2")
