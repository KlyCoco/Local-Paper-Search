"""Exercise real Office files through the browser and an isolated SQLite library."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from docx import Document
from docx.oxml.ns import qn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import expect, sync_playwright
from pptx import Presentation
from pptx.util import Inches

from paper_search.database import Database
from paper_search.services.extraction import find_soffice
from stage1_smoke import COMPOUND_FILE_MAGIC, ROOT, check_preview, service
from stage6_browser import import_selected, search


def browser_app():
    from paper_search.main import create_app

    app = create_app()
    dist = ROOT / "frontend/dist"
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        return FileResponse(dist / "index.html")

    return app


def word_fixture(path, phrase):
    document = Document()
    document.add_paragraph("文献正文第一页")
    document.add_page_break()
    run = document.add_paragraph().add_run(phrase)
    run.font.name = "Microsoft YaHei"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    document.save(path)


def slide_fixture(path, *, legacy=False):
    presentation = Presentation()
    presentation.slides.add_slide(presentation.slide_layouts[6])
    slide = presentation.slides.add_slide(presentation.slide_layouts[1])
    slide.shapes.title.text = "古籍幻灯标题" if legacy else "卫星遥感标题"
    for shape in (slide.shapes.title, slide.placeholders[1]):
        shape.text_frame.paragraphs[0].font.name = "Microsoft YaHei"
    if not legacy:
        slide.placeholders[1].text = "长江水文正文"
        slide.shapes.add_textbox(Inches(1), Inches(3), Inches(4), Inches(0.4)).text = "城市热岛文本框"
        table = slide.shapes.add_table(1, 2, Inches(1), Inches(4), Inches(5), Inches(0.5)).table
        table.cell(0, 0).text, table.cell(0, 1).text = "潮汐变化表格", "观测数据"
    slide._element.set("show", "0")
    presentation.save(path)


def fixtures(folder: Path, office: str | None):
    word_fixture(folder / "中文研究.docx", "量子纠缠研究")
    slide_fixture(folder / "中文课件.pptx")
    expected = {
        "中文研究.docx": ("preview_page", ("量子纠缠",)),
        "中文课件.pptx": ("slide", ("卫星遥感", "长江水文", "城市热岛", "潮汐变化")),
    }
    if office:
        seeds = folder.parent / "seeds"
        seeds.mkdir()
        word_fixture(seeds / "旧版中文研究.docx", "磁场测量研究")
        slide_fixture(seeds / "旧版中文课件.pptx", legacy=True)
        profile = f"-env:UserInstallation={(folder.parent / 'fixture-profile').as_uri()}"
        for source, target, filter_name in (
            ("旧版中文研究.docx", "旧版中文研究.doc", "doc:MS Word 97"),
            ("旧版中文课件.pptx", "旧版中文课件.ppt", "ppt:MS PowerPoint 97"),
        ):
            subprocess.run([office, profile, "--headless", "--convert-to", filter_name, "--outdir",
                            str(folder), str(seeds / source)], check=True, timeout=90, capture_output=True)
            assert (folder / target).read_bytes().startswith(COMPOUND_FILE_MAGIC)
        expected["旧版中文研究.doc"] = ("preview_page", ("磁场测量",))
        expected["旧版中文课件.ppt"] = ("slide", ("古籍幻灯",))
    (folder / "伪装文本.docx").write_text("纯文本伪装", encoding="utf-8")
    return expected


def verify(page, binding, expected, db_path, backend):
    page.set_default_timeout(240_000)
    # Load the real CLI folder binding with the same session key as the native picker.
    encoded = json.dumps(json.dumps(binding, ensure_ascii=False))
    page.add_init_script(f"sessionStorage.setItem('paper-search-managed-folder', {encoded});")
    page.goto("/library")
    failed_name = "伪装文本.docx"
    result = import_selected(page, *expected, failed_name)
    assert (result["imported"], result["failed"]) == (len(expected), 1), result
    items = {item["source_name"]: item for item in result["items"]}
    rows = page.get_by_role("region", name="逐项导入结果")
    for name, item in items.items():
        row = rows.get_by_role("row").filter(has=page.get_by_role("rowheader", name=name, exact=True))
        status = "失败" if name == failed_name else "已导入"
        expect(row.get_by_role("cell", name=status, exact=True)).to_be_visible()
        expect(row.get_by_role("cell", name=item["message"], exact=True)).to_be_visible()
    assert items[failed_name]["paper_id"] is None
    with Database(db_path).connect() as conn:
        assert conn.execute("SELECT count(*) FROM papers").fetchone()[0] == len(expected)
    for name, (kind, terms) in expected.items():
        paper = items[name]["paper_id"]
        handoff = Database(db_path).text_handoff(paper, 1)
        location = {"kind": kind, "number": 2}
        for term in terms:
            assert any(term in segment["text"] and segment["location"] == location
                       for segment in handoff["text_segments"]), (term, handoff)
            matched = search(page, term)
            assert any(item["paper_id"] == paper and item["location"] == location
                       for item in matched["items"]), (term, matched)
            expect(page.locator('[data-test="result-title-btn"]').filter(has_text=Path(name).stem)).to_be_visible()
        check_preview(backend, paper, 1, 2)
        print(f"PASS {name}: browser import, SQLite text, search and page-2 preview ({', '.join(terms)})")
    print("PASS 伪装文本.docx: front-end failure consistent with API, no SQLite record")


def run(modern_only):
    office = None if modern_only else find_soffice()
    if not office and not modern_only:
        raise RuntimeError("Legacy Office acceptance requires LibreOffice")
    with TemporaryDirectory(prefix="office-browser-", dir=ROOT / "data") as temp:
        work = Path(temp)
        folder = work / "中文资料"
        folder.mkdir()
        expected = fixtures(folder, office)
        db_path = work / "library.sqlite3"
        pythonpath = os.pathsep.join(str(ROOT / path) for path in ("backend/src", "backend/tests"))
        env = os.environ | {"PAPER_SEARCH_DB": str(db_path), "PYTHONPATH": pythonpath,
                            "PYTHONUTF8": "1", "TMP": str(work), "TEMP": str(work)}
        if modern_only:
            env["PAPER_SEARCH_SOFFICE"] = str(work / "unavailable-soffice.exe")
        binding = json.loads(subprocess.check_output(
            [sys.executable, "-m", "paper_search", "bind-folder", str(folder)], env=env,
        ))
        with service(env, work / "backend.log", "office_browser:browser_app") as backend:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="msedge", headless=True)
                try:
                    verify(browser.new_page(base_url=backend.removesuffix("/api/v1")), binding, expected, db_path, backend)
                finally:
                    browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--modern-only", action="store_true")
    run(parser.parse_args().modern_only)
