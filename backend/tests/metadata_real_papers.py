"""Compare real PDF extraction with official arXiv metadata, then test browser backfill."""

import hashlib
import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from paper_search.database import Database, Source
from paper_search.services.arxiv import fetch_arxiv_citation, read_arxiv, MAX_PDF_BYTES
from paper_search.services.extraction import Extracted, Segment, read_pdf_metadata
from paper_search.services.metadata_enrichment import same_title
from paper_search.services.structured import Metadata
from stage1_smoke import ROOT, service
from stage6_browser import frontend

PAPERS = {
    "2005.14165v4": (31, 2020, ("language models", "few-shot", "gpt-3")),
    "2307.09288v2": (68, 2023, ("llama 2", "chat models")),
    "1810.04805v2": (4, 2019, ("bert", "bidirectional transformer")),
    "2010.11929v2": (12, 2021, ("image recognition", "vision")),
}


def paper_cases():
    download_dir = ROOT / "data" / "metadata-validation"
    download_dir.mkdir(exist_ok=True)
    for identifier, (count, year, keywords) in PAPERS.items():
        original = download_dir / (identifier.split("v")[0] + ".pdf")
        if not original.exists():
            pdf = read_arxiv("https://arxiv.org/pdf/" + identifier, "application/pdf", MAX_PDF_BYTES, 20)
            assert pdf.startswith(b"%PDF-")
            original.write_bytes(pdf)
        content = original.read_bytes()
        parsed = read_pdf_metadata(content)
        reference = fetch_arxiv_citation(identifier)
        assert reference.identifier == identifier and reference.title
        assert parsed.arxiv_id == identifier and same_title(parsed.title, reference.title)
        assert len(parsed.authors) == len(reference.authors) == count, (identifier, parsed.authors, reference.authors)
        assert parsed.authors == reference.authors, [(a, b) for a, b in zip(parsed.authors, reference.authors, strict=True) if a != b]
        assert parsed.year == year
        assert parsed.sources["keywords"]["kind"] == "generated"
        assert all(term in " ".join(parsed.keywords).casefold() for term in keywords), parsed.keywords
        print(f"PASS offline PDF {identifier} title, ordered authors {count}/{count}, year {year}, generated {parsed.keywords}",
              flush=True)
        yield identifier, content, parsed, reference
        time.sleep(3)


def run():
    cases = list(paper_cases())
    expect.set_options(timeout=20_000)
    with TemporaryDirectory(prefix="metadata-browser-", dir=ROOT / "data") as temp, sync_playwright() as pw:
        root = Path(temp)
        folder = root / "papers"
        folder.mkdir()
        db = Database(root / "library.sqlite3")
        db.initialize()
        binding = db.bind_folder(folder)
        legacy = {}
        for identifier, content, parsed, reference in cases:
            name = f"{identifier}.pdf"
            source = Source(f"file:{binding['folder_id']}:{name}", name, hashlib.sha256(content).hexdigest(),
                            binding["folder_id"], (folder / name).as_posix())
            # Load the existing snapshots with a filename title and a truncated byline.
            saved = db.save_version(source, Metadata(Path(name).stem, parsed.authors[:2]),
                                    Extracted([Segment("Previously indexed text", 1, "pdf_page", 1)], 1), content)
            legacy[identifier] = (saved[1], content, parsed, reference)
        bert = legacy["1810.04805v2"][0]
        db.patch_metadata(bert, {"authors": ["Manual author"], "keywords": [], "year": None})
        environment = os.environ | {"PAPER_SEARCH_DB": str(db.path), "PYTHONPATH": str(ROOT / "backend/src"),
                                    "PYTHONUTF8": "1"}
        with service(environment, root / "backend.log") as base, frontend(base, root / "frontend.log") as origin:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            try:
                page = browser.new_page(base_url=origin)
                page.goto("/library")
                page.get_by_text("批量补全 PDF 元数据", exact=True).click()
                with page.expect_response("**/papers/metadata/backfill", timeout=40_000) as complete:
                    page.get_by_role("button", name="开始补全").click()
                result = complete.value.json()
                assert result["updated"] == 4 and result["failed"] == 0, result
                expect(page.get_by_text("已更新 4 篇", exact=False)).to_be_visible()
                for identifier, (paper_id, content, parsed, reference) in legacy.items():
                    url = f"/api/v1/papers/{paper_id}"
                    record = page.request.get(url).json()
                    assert record["version"] == 1 and same_title(record["title"], reference.title)
                    assert page.request.get(url + "/file").body() == content
                    assert record["text_segments"][0]["text"] == "Previously indexed text"
                    expected_kind = "manual" if paper_id == bert else "original"
                    assert record["metadata_sources"]["year"]["kind"] == expected_kind
                    if paper_id == bert:
                        assert (record["authors"], record["year"], record["keywords"]) == (["Manual author"], None, [])
                    else:
                        assert record["authors"] == list(parsed.authors) and record["year"] == parsed.year
                        assert record["keywords"] == list(parsed.keywords)
                vit = legacy["2010.11929v2"][0]
                external = page.request.post("/api/v1/papers/metadata/backfill",
                                             data={"external": True, "paper_ids": [vit]}, timeout=30_000).json()
                assert external["updated"] == 1 and external["items"][0]["warning"] is None, external
                record = page.request.get(f"/api/v1/papers/{vit}").json()
                assert record["title"] == legacy["2010.11929v2"][3].title
                assert record["metadata_sources"]["title"]["kind"] == "external"
                page.goto(f"/papers/{vit}")
                expect(page.get_by_text("外部补全 · arXiv 2010.11929v2")).to_be_visible()
                expect(page.get_by_text("原文提取 · 首页发表说明")).to_be_visible()
                expect(page.get_by_text("算法生成 · 本地标题与摘要短语加权")).to_be_visible()
                print("PASS Edge bulk backfill, manual locks (including blank fields), external verification, untouched PDF bytes, text and versions",
                      flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    run()
