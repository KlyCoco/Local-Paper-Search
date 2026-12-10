import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pymupdf

from paper_search.database import Database
from paper_search.errors import LibraryError
from paper_search.services.arxiv import MAX_FILENAME_BYTES, download_arxiv_pdf, pdf_filename
from paper_search.services.importer import Importer


class ArxivDownloadTests(unittest.TestCase):
    def test_filename_keeps_unicode_and_identifier_within_byte_limit(self):
        self.assertEqual(pdf_filename('BERT: Pre-training <> / of "Transformers"?', "1810.04805"),
                         "BERT_Pre-training_of_Transformers_1810.04805.pdf")
        name = pdf_filename("长标题" * 200, "1810.04805v2")
        self.assertLessEqual(len(name.encode()), MAX_FILENAME_BYTES)
        self.assertTrue(name.endswith("_1810.04805v2.pdf"))
        self.assertEqual(pdf_filename("<>:.", "hep-th/9901001"), "hep-th_9901001.pdf")

    def test_title_unavailable_still_downloads_requested_pdf(self):
        with patch("paper_search.services.arxiv.read_arxiv", side_effect=[TimeoutError(), b"%PDF-1.7"]) as read:
            pdf, filename, metadata = download_arxiv_pdf("https://arxiv.org/abs/1810.04805v1")
        self.assertEqual((pdf, filename, metadata.identifier), (b"%PDF-1.7", "1810.04805v1.pdf", "1810.04805v1"))
        self.assertEqual(read.call_args.args[0], "https://arxiv.org/pdf/1810.04805v1")

    def test_invalid_identifier_cannot_trigger_an_external_request(self):
        with patch("paper_search.services.arxiv.read_arxiv") as read:
            for value in ("../1234567", "https://example.org/abs/1810.04805"):
                with self.assertRaises(LibraryError):
                    download_arxiv_pdf(value)
        read.assert_not_called()

    def test_renamed_pdf_keeps_download_metadata_and_manual_edits(self):
        with TemporaryDirectory() as temp, pymupdf.open() as doc:
            root = Path(temp)
            doc.new_page().insert_text((60, 60), "Versioned PDF body")
            pdf = doc.tobytes()
            path = root / "renamed.pdf"
            path.write_bytes(pdf)
            db = Database(root / "library.sqlite3")
            db.initialize()
            folder = db.bind_folder(root)["folder_id"]
            digest = hashlib.sha256(pdf).hexdigest()
            metadata = {"identifier": "1810.04805v2", "title": "Canonical title",
                        "authors": ["Known Author"], "abstract": "Official abstract.",
                        "doi": "10.1000/source", "arxiv_doi": "10.48550/arXiv.1810.04805"}
            db.save_arxiv_download(digest, metadata)
            db.save_arxiv_download(digest, {"identifier": "1810.04805", "title": "", "doi": ""})
            importer = Importer(db)
            paper_id = importer.managed(folder, [path.name])[0]["paper_id"]
            detail = db.detail(paper_id)
            self.assertEqual(detail["source_name"], path.name)
            self.assertEqual((detail["title"], detail["authors"], detail["abstract"]),
                             (metadata["title"], metadata["authors"], metadata["abstract"]))
            self.assertEqual(detail["arxiv"], metadata)
            self.assertEqual(db.history(paper_id)["items"][0]["arxiv_id"], "1810.04805v2")
            self.assertEqual(db.snapshot(paper_id), (path.name, pdf))
            self.assertEqual(db.patch_metadata(paper_id, {"title": "Manual title"})["arxiv"], metadata)
            self.assertEqual(importer.managed(folder, [path.name])[0]["status"], "skipped")
            self.assertEqual(db.detail(paper_id)["title"], "Manual title")
            self.assertEqual(db.detail(paper_id)["version"], 1)
