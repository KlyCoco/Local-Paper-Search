"""Browser acceptance for SQLite-backed inventory, history, and source versions."""

import os
import socket
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from paper_search.database import Database
from paper_search.services.importer import Importer
from stage1_smoke import ROOT, service
from stage6_browser import frontend, import_selected, original, wait_for_preview


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def check_file(page, name, state):
    row = page.locator(".inventory-row").filter(has=page.get_by_role("checkbox", name=name, exact=True))
    expect(row.locator('[data-test="file-state"]')).to_have_text(state)


def check_persisted(page):
    expect(page.get_by_role("heading", name="已入库文献")).to_be_visible()
    check_file(page, "课件.pdf", "已导入")
    check_file(page, "坏文件.pdf", "导入失败")
    expect(page.get_by_label("查看导入批次")).to_contain_text("最近一次")
    expect(page.get_by_text("已保存 V2", exact=True)).to_be_visible()


def verify_index_and_versions(page, paper_id, first, second):
    expect(page.get_by_role("link", name="预览原文", exact=True)).to_be_visible()
    page.get_by_role("link", name="预览原文", exact=True).click()
    wait_for_preview(page, f"/api/v1/papers/{paper_id}/versions/2/preview?page=1")
    expect(page.get_by_role("heading", name="版本记录")).to_be_visible()
    page.get_by_role("link", name="打开阅读器，V1", exact=True).click()
    wait_for_preview(page, f"/api/v1/papers/{paper_id}/versions/1/preview?page=1")
    for version, data in ((1, first), (2, second)):
        snapshot = page.request.get(f"/api/v1/papers/{paper_id}/versions/{version}/file")
        assert snapshot.ok and snapshot.body() == data
    assert page.request.get("/api/v1/search?q=version1page2only&mode=exact").json()["total"] == 0
    hits = page.request.get("/api/v1/search?q=version2page2only&mode=exact").json()["items"]
    assert [(hit["paper_id"], hit["version"], hit["page"]) for hit in hits] == [(paper_id, 2, 2)]


def verify_formula_card(page):
    # Isolate rendering with controlled math. Library persistence uses the real APIs throughout.
    endpoint = "**/api/v1/recommendations"
    article = {"title": "Rendering check", "abstract": r"Inline $x^2$ and display $$\frac{1}{2}$$.",
               "authors": ["Test"], "source": "Browser fixture", "categories": [],
               "url": "https://example.org/formula", "published_at": None, "relevance": 0.5,
               "reason": "Fixture", "matched_keywords": ["math"], "related_papers": []}
    page.route(endpoint, lambda route: route.fulfill(json={
        "updated_at": "2026-12-09T05:00:00Z", "mode": "personalized", "items": [article],
    }))
    page.goto("/recommendations")
    details = page.locator("article details")
    expect(details).to_be_visible()
    assert details.get_attribute("open") is None
    expect(details.locator("math")).to_have_count(0)
    details.locator("summary").click()
    expect(details.locator("math")).to_have_count(2)
    expect(details.locator("mfrac")).to_have_count(1)
    expect(page.locator("article meter")).to_have_attribute("value", "0.5")
    page.unroute(endpoint)


def verify_partial_and_retained(page, folder):
    path = folder / "逐行验收.csv"
    header = "title,authors,year,keywords,abstract\n"
    path.write_text(header + "甲,,,,\n乙,,,,\n丙,,,,\n", encoding="utf8")
    page.goto("/library")
    assert import_selected(page, path.name)["imported"] == 3
    path.write_text(header + "甲,,,,\n,,,,\n", encoding="utf8")
    result = import_selected(page, path.name)
    assert (result["retained"], result["failed"], result["skipped"]) == (1, 1, 1)
    page.get_by_label("文件状态").select_option("partial")
    check_file(page, path.name, "部分导入")
    expect(page.locator(".inventory-row")).to_have_count(1)
    expect(page.locator(".inventory-row")).to_contain_text("title 不能为空")
    results = page.get_by_role("region", name="导入历史")
    expect(results.get_by_role("heading", name="逐项导入结果 · 部分导入")).to_be_visible()
    expect(results.get_by_text("已保留 1", exact=True)).to_be_visible()
    page.get_by_label("筛选逐项结果").select_option("failed")
    expect(results.locator("tbody tr")).to_have_count(1)
    expect(results.locator("tbody tr")).to_contain_text("第 2 条")
    expect(results.locator("tbody tr")).to_contain_text("title 不能为空")
    page.reload()
    page.get_by_label("筛选逐项结果").select_option("retained")
    expect(results.locator("tbody tr")).to_have_count(1)
    expect(results.locator("tbody tr")).to_contain_text("源文件缺少原第 3 条")
    (folder / "课件.pdf").write_bytes(b"broken PDF")
    page.get_by_role("button", name="同步目录").click()
    alert = page.get_by_role("alert")
    expect(alert).to_contain_text("课件.pdf")
    expect(alert).to_contain_text("保留 V2")
    expect(alert).to_contain_text("PDF 解析失败")
    print("PASS real progress stream, partial-file filter, row failures, retained history and failed PDF sync", flush=True)


def run():
    expect.set_options(timeout=15_000)
    with TemporaryDirectory(prefix="library-state-", dir=ROOT / "data") as temporary, sync_playwright() as playwright:
        work = Path(temporary)
        folder = work / "papers"
        folder.mkdir()
        first, second = original(1), original(2)
        paper = folder / "课件.pdf"
        paper.write_bytes(first)
        (folder / "坏文件.pdf").write_bytes(b"This is not a PDF")
        (folder / "旧记录.csv").write_text("title,authors,year,keywords,abstract\n旧记录,,,,\n", encoding="utf-8")
        db = Database(work / "library.sqlite3")
        db.initialize()
        folder_id = db.bind_folder(folder)["folder_id"]
        assert Importer(db).managed(folder_id, ["旧记录.csv"])[0]["status"] == "imported"
        # Simulate a pre-feature database retaining papers, versions and text segments.
        with db.connect(write=True) as connection:
            for table in ("import_attempts", "import_batches", "selected_folder"):
                connection.execute(f"DROP TABLE {table}")
        environment = os.environ | {"PAPER_SEARCH_DB": str(db.path), "PYTHONUTF8": "1",
                                    "PYTHONPATH": str(ROOT / "backend/src")}
        web_port, backend_port = free_port(), free_port()
        while web_port == backend_port:
            backend_port = free_port()
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        try:
            with service(environment, work / "backend.log", port=backend_port) as backend:
                with frontend(backend, work / "frontend.log", port=web_port) as origin:
                    page = browser.new_page(base_url=origin, viewport={"width": 1120, "height": 640})
                    page.goto("/library")
                    check_file(page, "旧记录.csv", "已导入")
                    check_file(page, paper.name, "未导入")
                    imported = import_selected(page, paper.name, "坏文件.pdf")
                    assert imported["imported"] == imported["failed"] == 1
                    paper_id = next(item["paper_id"] for item in imported["items"] if item["paper_id"])
                    check_file(page, paper.name, "已导入")
                    check_file(page, "坏文件.pdf", "导入失败")
                    paper.write_bytes(second)
                    page.get_by_role("button", name="刷新文件列表").click()
                    check_file(page, paper.name, "待更新")
                    assert import_selected(page, paper.name)["versioned"] == 1

                    page.get_by_label("标题、作者或文件名").fill("课件")
                    page.get_by_label("文献类型").select_option("file")
                    page.get_by_role("button", name="筛选文献").click()
                    expect(page.get_by_role("link", name="详情与版本")).to_have_count(1)
                    page.evaluate("window.scrollTo(0, 220)")
                    page.wait_for_function("window.scrollY >= 180")
                    page.get_by_role("link", name="RSS 推荐", exact=True).evaluate("(link) => link.click()")
                    expect(page.get_by_role("heading", name="RSS 推荐")).to_be_visible()
                    page.get_by_role("link", name="文献管理", exact=True).click()
                    check_persisted(page)
                    page.wait_for_function("window.scrollY >= 180")
                    page.reload()
                    check_persisted(page)
                    expect(page.get_by_label("标题、作者或文件名")).to_have_value("课件")
                    expect(page.get_by_label("文献类型")).to_have_value("file")
                    storage = page.context.storage_state()
                    page.close()
                    print("PASS imports, all four file states, RSS round-trip, scroll, filters and reload", flush=True)

            with service(environment, work / "restarted.log", port=backend_port) as backend:
                with frontend(backend, work / "frontend-restarted.log", port=web_port) as origin:
                    context = browser.new_context(base_url=origin, storage_state=storage)
                    page = context.new_page()
                    assert urlsplit(origin).port == web_port
                    page.goto("/library")
                    expect(page.get_by_text(folder.as_posix(), exact=True)).to_be_visible()
                    check_persisted(page)
                    check_file(page, "旧记录.csv", "已导入")
                    expect(page.get_by_label("文献类型")).to_have_value("file")
                    page.get_by_label("查看导入批次").select_option(index=1)
                    expect(page.get_by_text("已保存 V1", exact=True)).to_be_visible()
                    expect(page.get_by_role("table").last.get_by_text("坏文件.pdf", exact=True)).to_be_visible()
                    verify_index_and_versions(page, paper_id, first, second)
                    verify_formula_card(page)
                    verify_partial_and_retained(page, folder)
                    print("PASS both services restarted, folder and history restored, V1/V2 bytes and index verified; RSS MathML rendered",
                          flush=True)
        finally:
            browser.close()


if __name__ == "__main__":
    run()
