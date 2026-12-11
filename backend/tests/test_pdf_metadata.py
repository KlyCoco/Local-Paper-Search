import hashlib
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pymupdf

from paper_search.database import Database, Source
from paper_search.services.extraction import Extracted, Segment, read_pdf_metadata
from paper_search.services.importer import Importer
from paper_search.services.metadata_backfill import MetadataBackfill, matching_work
from paper_search.services.stats_keywords import effective_keyword_labels
from paper_search.services.structured import Metadata


def paper_pdf(*, info=None, xmp=None, title="Transparent Models for Local Search", front=True):
    with pymupdf.open() as document:
        page = document.new_page()
        if front:
            for y, size, text in (
                (55, 12, "Research Article"),
                (91, 21, title),
                (120, 12, "Alice Morgan and Ben Lee"),
                (142, 10, "Department of Computing, Example University"),
                (163, 10, "Published online: 12 February 2021"),
                (203, 13, "Abstract"),
                (220, 10, "We evaluate interpretable ranking models using a reproducible collection"),
                (232, 10, "of English papers and compare them across bibliographic sources."),
                (253, 10, "Keywords: Explainable AI; Document ranking; explainable ai"),
                (278, 13, "1 Introduction"),
                (295, 11, "This body text does not belong to the abstract."),
            ):
                page.insert_text((52, y), text, fontsize=size)
        else:
            page.insert_text((52, 80), "Ordinary text is available for full-text search.", fontsize=11)
        document.new_page().insert_text((52, 80), "SECOND PAGE BODY", fontsize=11)
        if info:
            document.set_metadata(info)
        if xmp:
            document.set_xml_metadata(xmp)
        return document.tobytes()


class PdfMetadataTests(unittest.TestCase):
    def test_shared_keyword_policy_keeps_supported_terms_and_rejects_fragments(self):
        terms = ("中浓度 与", "与压强影响", "化学平衡中浓度", "机器学习", "倒排索引", "Document ranking")
        self.assertEqual(list(effective_keyword_labels(terms, "generated").values()),
                         ["机器学习", "倒排索引", "Document ranking"])
        self.assertEqual(list(effective_keyword_labels(terms, "manual").values()), ["中浓度与", *terms[1:]])

    def test_chinese_title_byline_placeholder_and_original_keywords(self):
        with pymupdf.open() as document:
            page = document.new_page()
            for x, y, size, text in (
                (430, 43, 9, "学术教学研究"), (165, 94, 21, "面向科学计算的"),
                (165, 123, 21, "高精度数值方法"), (239, 151, 11, "王 伟、李 芳"),
                (205, 171, 10, "示例大学计算机科学学院"),
                (62, 202, 10, "摘要：本文研究科学计算中的高精度数值积分及其误差。"),
                (62, 222, 10, "关键词：科学计算；数值积分、误差分析，FFT"),
                (62, 254, 10, "一、模型建立"),
            ):
                page.insert_text((x, y), text, fontsize=size, fontname="china-s")
            page.insert_text((227, 151), "*", fontsize=11)
            document.set_metadata({"author": "未知作者", "creationDate": "D:20251201"})
            content = document.tobytes()
        parsed = read_pdf_metadata(content)
        self.assertEqual(parsed.title, "面向科学计算的高精度数值方法")
        self.assertEqual(parsed.authors, ("王伟", "李芳"))
        self.assertIsNone(parsed.year)
        self.assertEqual(parsed.keywords, ("科学计算", "数值积分", "误差分析", "FFT"))
        self.assertTrue(parsed.abstract.endswith("误差。"))

        with TemporaryDirectory() as directory:
            database = Database(Path(directory) / "library.sqlite3")
            database.initialize()
            filename = "面向科学计算的 高精度数值方法.pdf"
            sources = {"keywords": {"kind": "generated", "detail": "旧版自动关键词"}}
            for number, authors in enumerate((["作者未知"], ["未知作者"], ["作者未填写"], [""], [], None)):
                source = Source(f"scan:{number}", filename, hashlib.sha256(content).hexdigest())
                _, paper_id, _ = database.save_version(
                    source, Metadata(Path(filename).stem, authors=authors, keywords=("的高精度",), sources=sources),
                    Extracted([Segment("Legacy text", 1, "pdf_page", 1)], 1), content,
                )
                result = MetadataBackfill(database).run({paper_id}, False)["items"][0]
                self.assertEqual(result["status"], "updated")
                self.assertEqual(result["missing_fields"], ["year"])
                self.assertEqual(database.detail(paper_id)["authors"], list(parsed.authors))
                self.assertEqual(database.detail(paper_id)["keywords"], list(parsed.keywords))
                self.assertEqual(database.snapshot(paper_id, 1)[1], content)

    def test_catalog_matches_doi_or_unique_corroborated_title(self):
        title = "A reproducible numerical study of document rankings"
        work = {"title": title, "authors": ("Alice Morgan",), "year": 2024, "doi": "10.1000/a"}
        self.assertEqual(matching_work([work], "10.1000/a", title, (), None), work)
        self.assertEqual(matching_work([work], None, title, ["Alice Morgan"], None), work)
        self.assertEqual(matching_work([work], None, title, [], 2024), work)
        self.assertIsNone(matching_work([work], None, title, [], None))
        self.assertIsNone(matching_work([work], "10.1000/b", title, (), None))
        self.assertIsNone(matching_work([work, work | {"doi": "10.1000/b"}], None, title, [], 2024))

    def test_catalog_fallback_writes_only_missing_fields_with_provenance(self):
        title = "A reproducible numerical study of document rankings"
        work = {"title": title, "authors": ("Alice Morgan",), "year": 2024, "doi": "10.1000/a", "abstract": "New text"}
        local = Metadata(title, authors=("A. Morgan",), abstract="Original abstract", doi=work["doi"])
        with patch("paper_search.services.metadata_backfill.catalog_works", side_effect=[[], [work]]) as lookup:
            parsed, arxiv, _ = MetadataBackfill(Database()).online(local, {"year": None}, {"year"})
        self.assertEqual([call.args[0] for call in lookup.call_args_list], ["Crossref", "OpenAlex"])
        self.assertIsNone(arxiv)
        self.assertEqual((parsed.year, parsed.authors, parsed.abstract), (2024, local.authors, local.abstract))
        self.assertEqual(parsed.sources["year"], {"kind": "external", "detail": "OpenAlex 10.1000/a"})

    def test_reads_first_page_title_byline_publication_date_and_labelled_sections(self):
        metadata = read_pdf_metadata(paper_pdf(info={"title": "978-3-032-02515-9", "creationDate": "D:20251201"}))
        self.assertEqual(metadata.title, "Transparent Models for Local Search")
        self.assertEqual(metadata.authors, ("Alice Morgan", "Ben Lee"))
        self.assertEqual(metadata.year, 2021)
        self.assertEqual(metadata.keywords, ("Explainable AI", "Document ranking"))
        self.assertTrue(metadata.abstract.endswith("across bibliographic sources."))
        self.assertNotIn("Introduction", metadata.abstract)

    def test_prefers_structured_title_author_and_explicit_publication_date(self):
        metadata = read_pdf_metadata(paper_pdf(info={"title": "Secondary PDF Info Title", "author": "Editor Name"}, xmp="""
            <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
                     xmlns:dc="http://purl.org/dc/elements/1.1/"
                     xmlns:prism="http://prismstandard.org/namespaces/basic/2.0/">
              <rdf:Description prism:publicationDate="2022-06-09">
                <dc:title><rdf:Alt><rdf:li xml:lang="x-default">Verified Publisher Title</rdf:li></rdf:Alt></dc:title>
                <dc:creator><rdf:Seq><rdf:li>Chris Doe</rdf:li><rdf:li>J. Lee</rdf:li></rdf:Seq></dc:creator>
                <dc:subject><rdf:Bag><rdf:li>Machine learning</rdf:li></rdf:Bag></dc:subject>
              </rdf:Description>
            </rdf:RDF>
        """))
        self.assertEqual(metadata.title, "Verified Publisher Title")
        self.assertEqual(metadata.authors, ("Chris Doe", "J. Lee"))
        self.assertEqual(metadata.year, 2022)
        self.assertEqual(metadata.keywords, ("Explainable AI", "Document ranking"))

    def test_keeps_property_fallbacks_and_ignores_creation_date_and_generic_subject(self):
        metadata = read_pdf_metadata(paper_pdf(front=False, info={
            "title": "Real Title from PDF Properties", "author": "Morgan, Alice",
            "keywords": "Explainable AI, local search", "creationDate": "D:20260101", "subject": "Computing",
        }, xmp="<broken"))
        self.assertEqual(metadata, Metadata("Real Title from PDF Properties", ("Morgan, Alice",),
                                            keywords=("Explainable AI", "local search")))

    def test_does_not_guess_year_or_authors_from_conflicting_dates_and_file_times(self):
        metadata = read_pdf_metadata(paper_pdf(front=False, info={
            "title": "Vision Transformer Methods", "creationDate": "D:20251201",
        }, xmp="""
            <description xmlns:dcterms="http://purl.org/dc/terms/">
              <dcterms:issued>2022-06-09</dcterms:issued>
              <dcterms:issued>2023-06-09</dcterms:issued>
            </description>
        """))
        self.assertIsNone(metadata.year)
        self.assertFalse(metadata.authors)
        self.assertNotIn("year", metadata.sources)
        self.assertEqual(metadata.sources["keywords"]["kind"], "generated")

    def test_reads_author_columns_and_conference_year(self):
        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((52, 35), "Published as a conference paper at ICLR 2023", fontsize=10)
            page.insert_text((52, 87), "An Indexed Library for Scholarly Work", fontsize=21)
            for x, y, name, address in (
                (52, 145, "Alice Morgan", "alice@example.org"),
                (250, 145, "Ben Lee", "ben.lee@example.org"),
                (52, 199, "Clara Cruz", "ccruz@example.org"),
            ):
                page.insert_text((x, y), name, fontsize=12)
                page.insert_text((x, y + 14), "Example University", fontsize=10)
                page.insert_text((x, y + 25), address, fontsize=10)
            page.insert_text((52, 250), "Abstract", fontsize=12)
            page.insert_text((52, 265), "We compare models across two real collections of scholarly publications.", fontsize=10)
            page.insert_text((52, 285), "Keywords", fontsize=10, fontname="hebo")
            page.insert_text((102, 285), "Academic indexing · Local search", fontsize=10)
            metadata = read_pdf_metadata(document.tobytes())
        self.assertEqual(metadata.authors, ("Alice Morgan", "Ben Lee", "Clara Cruz"))
        self.assertEqual(metadata.year, 2023)
        self.assertEqual(metadata.keywords, ("Academic indexing", "Local search"))

    def test_imports_shared_keywords_and_backfills_a_migrated_library_without_new_version(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            database = Database(root / "library.sqlite3")
            database.initialize()
            folder_id = database.bind_folder(root)["folder_id"]
            filename = "978-3-032-02515-9.pdf"
            content = paper_pdf()
            (root / filename).write_bytes(content)
            source = Source(f"file:{folder_id}:{os.path.normcase(filename)}", filename,
                            hashlib.sha256(content).hexdigest(), folder_id, (root / filename).as_posix())
            segments = [Segment("Legacy body", 1, "pdf_page", 1)]
            _, paper_id, _ = database.save_version(source, Metadata(Path(filename).stem, ("Manual author",)),
                                                    Extracted(segments, 2), content)
            with database.connect(write=True) as connection:
                connection.execute("ALTER TABLE papers DROP COLUMN manual_metadata")
            database.initialize()
            database.patch_metadata(paper_id, {"abstract": ""})
            importer = Importer(database)
            original = database.detail(paper_id)
            result = importer.managed(folder_id, [filename])[0]
            self.assertEqual((result["status"], result["version"]), ("skipped", 1))
            self.assertTrue(result["metadata_updated"])
            self.assertIn("已补录", result["message"])
            restored = database.detail(paper_id)
            self.assertEqual(restored["title"], "Transparent Models for Local Search")
            self.assertEqual(restored["authors"], ["Manual author"])
            self.assertEqual(restored["year"], 2021)
            self.assertEqual(restored["abstract"], "")
            self.assertEqual(restored["metadata_sources"]["abstract"]["kind"], "manual")
            self.assertEqual(restored["metadata_sources"]["keywords"]["kind"], "original")
            self.assertEqual(restored["text_segments"], original["text_segments"])
            self.assertEqual(database.snapshot(paper_id, 1)[1], content)
            self.assertEqual(importer.managed(folder_id, [filename])[0]["message"], "内容未变化，已跳过")

            (root / "second.pdf").write_bytes(paper_pdf(title="Evaluating Open Academic Indexes"))
            second = importer.managed(folder_id, ["second.pdf"])[0]
            self.assertEqual(second["status"], "imported")
            records = database.search_records()
            self.assertEqual([record["keywords"] for record in records], [["Explainable AI", "Document ranking"]] * 2)
            self.assertEqual(database.history(second["paper_id"])["items"][0]["page_count"], 2)
            self.assertEqual(database.detail(second["paper_id"])["page_count"], 2)

            database.patch_metadata(second["paper_id"], {"title": "second", "year": None, "keywords": []})
            (root / "second.pdf").write_bytes(paper_pdf(title="Evaluating Updated Academic Indexes"))
            update = importer.managed(folder_id, ["second.pdf"])[0]
            self.assertEqual((update["status"], update["version"]), ("versioned", 2))
            record = database.detail(second["paper_id"])
            self.assertEqual((record["title"], record["year"], record["keywords"]), ("second", None, []))
