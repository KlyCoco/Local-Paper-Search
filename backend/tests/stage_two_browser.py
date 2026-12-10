"""Acceptance for stage two through Edge, real files and live public arXiv feeds."""

import argparse
import base64
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from paper_search.database import Database
from paper_search.services.arxiv import download_arxiv_pdf
from stage1_smoke import ROOT, service
from stage6_browser import frontend

FEED = "https://rss.arxiv.org/rss/cs.IR"
INTEREST = "retrieval augmented generation"


def import_dropped(page, files):
    transfer = page.evaluate_handle("""files => {
      const data = new DataTransfer();
      for (const [name, encoded] of files) {
        const bytes = Uint8Array.from(atob(encoded), char => char.charCodeAt(0));
        data.items.add(new File([bytes], name));
      }
      return data;
    }""", [[name, base64.b64encode(data).decode()] for name, data in files])
    with page.expect_response("**/api/v1/imports/progress", timeout=40_000) as response:
        page.locator(".library-drop").dispatch_event("drop", {"dataTransfer": transfer})
    events = [json.loads(line) for line in response.value.text().splitlines()]
    assert [event["current"] for event in events if event.get("current")] == [name for name, _ in files]
    assert [event["done"] for event in events if not event.get("current") and "done" in event] == list(range(1, len(files) + 1))
    completed = [event for event in events if event.get("items")]
    assert [event["total"] for event in completed] == [len(files)] * len(files)
    expect(page.get_by_role("region", name="导入历史").get_by_role("heading", name="逐项导入结果")).to_be_visible()
    return events[-1]["result"]


def check_discovery(page, feed):
    page.goto("/recommendations")
    page.get_by_role("button", name="订阅与研究兴趣管理").click()
    expect(page.get_by_text("从本地文献提取")).to_be_visible()
    assert page.locator("fieldset .ps-badge").count() > 0
    page.get_by_role("button", name="添加兴趣").click()
    page.get_by_label("兴趣 1", exact=True).fill(INTEREST)
    page.get_by_role("button", name="删除订阅").first.click()
    page.get_by_role("button", name="添加订阅").click()
    page.get_by_label("订阅地址 1").fill(feed)
    page.get_by_label("名称", exact=True).fill("arXiv IR")
    page.get_by_label("启用", exact=True).uncheck()
    def save_feeds():
        with page.expect_response("**/recommendations/refresh", timeout=45_000) as refreshed:
            with page.expect_response("**/recommendations/settings") as saved:
                page.get_by_role("button", name="保存发现设置").click()
            assert saved.value.request.method == "PUT" and saved.value.ok
        expect(page.get_by_role("status").filter(has_text="订阅已保存")).to_be_visible()
        return refreshed.value

    assert save_feeds().json()["no_enabled_feeds"]
    page.get_by_label("启用", exact=True).check()
    response = save_feeds()
    page.get_by_role("button", name="最新文献").click()
    cache = response.json()
    assert response.ok and cache["fetched_count"] > 0 and cache["latest_items"], cache
    assert any("手动设置" in item["reason"] for item in cache["items"]), cache["items"]
    expect(page.locator("article")).to_have_count(len(cache["latest_items"]))
    article = page.locator("article").first
    original_url = article.get_by_role("link", name="查看原文").get_attribute("href")
    assert original_url.startswith("https://arxiv.org/abs/")
    article.get_by_role("button", name="收藏", exact=True).click()
    expect(article.get_by_role("button", name="取消收藏")).to_be_visible()
    page.get_by_role("navigation", name="文献发现视图").get_by_role("button", name="收藏", exact=True).click()
    expect(page.locator("article")).to_have_count(1)
    expect(page.locator("article a").first).to_have_attribute("href", original_url)

    page.get_by_text("按 arXiv 编号下载", exact=True).click()
    page.get_by_label("arXiv 编号或链接").fill("2005.11401")
    with page.expect_response("**/api/v1/arxiv/import", timeout=45_000) as imported:
        page.locator(".arxiv-download").get_by_role("button", name="下载并入库", exact=True).click()
    assert imported.value.json()["imported"] == 1, imported.value.text()

    page.get_by_role("button", name="订阅与研究兴趣管理").click()
    expect(page.get_by_label("兴趣 1", exact=True)).to_have_value(INTEREST)
    page.get_by_role("button", name="添加订阅").click()
    page.get_by_label("订阅地址 2").fill("http://127.0.0.1:1/unavailable.xml")
    assert save_feeds().status == 503
    page.get_by_role("button", name="最新文献").click()
    expect(page.get_by_role("alert")).to_contain_text("仍显示上次成功更新")
    expect(page.locator("article")).to_have_count(len(cache["latest_items"]))
    print(f"PASS RSS: {cache['fetched_count']} real articles; favorite, interest, source toggle, download-and-import, offline cache",
          flush=True)


def check_dashboard(page):
    page.goto("/stats")
    expect(page.get_by_role("heading", name="本地文献总量")).to_be_visible()
    expect(page.get_by_role("img", name="文件类型分布").locator("svg")).to_be_visible()
    stats = page.request.get("/api/v1/stats").json()
    assert stats["total"] == 2 and {"type": "PDF", "count": 2} in stats["file_types"]
    with page.expect_response("**/api/v1/benchmarks/search", timeout=180_000) as report:
        page.locator('[data-test="benchmark-run-btn"]').click()
    result = report.value.json()
    assert result["document_count"] == 10_000 and result["repetitions"] == 7
    assert result["items"] and all(item["same_ids"] for item in result["items"])
    expect(page.get_by_role("img", name="逐条查询加速比").locator("svg")).to_be_visible()
    assert page.request.get("/api/v1/stats").json() == stats
    print("PASS dashboard and actual benchmark " + json.dumps(result, ensure_ascii=False), flush=True)


def run(feed=FEED):
    expect.set_options(timeout=15_000)
    with TemporaryDirectory(prefix="stage-two-", dir=ROOT / "data") as temp, sync_playwright() as pw:
        work = Path(temp)
        folder = work / "papers"
        folder.mkdir()
        pdf, name, _ = download_arxiv_pdf("1810.04805")
        db = Database(work / "library.sqlite3")
        db.initialize()
        db.bind_folder(folder)
        environment = os.environ | {"PAPER_SEARCH_DB": str(db.path), "PYTHONUTF8": "1",
                                    "PYTHONPATH": str(ROOT / "backend/src"), "NO_PROXY": "127.0.0.1,localhost"}
        browser = pw.chromium.launch(channel="msedge", headless=True)
        try:
            with service(environment, work / "api.log") as backend, frontend(backend, work / "web.log") as origin:
                page = browser.new_page(base_url=origin)
                page.goto("/library")
                expect(page.locator(".library-drop")).to_be_visible()
                result = import_dropped(page, [(name, pdf), ("same-name-test.pdf", pdf), ("damaged.pdf", b"Broken PDF")])
                assert (result["imported"], result["skipped"], result["failed"]) == (1, 1, 1), result
                expect(page.get_by_label("查看导入批次")).to_contain_text("最近一次")
                (folder / "pending.txt").write_text("Awaiting import", encoding="utf-8")
                page.get_by_role("button", name="刷新文件列表").click()
                inventory = page.locator(".library-file-list")
                expect(inventory.get_by_role("checkbox")).to_have_count(2)
                page.get_by_role("button", name="全选当前列表").click()
                expect(page.get_by_role("button", name="导入所选文件（2）")).to_be_enabled()
                page.get_by_role("button", name="全选未导入文件").click()
                expect(inventory.get_by_role("checkbox", name="pending.txt")).to_be_checked()
                expect(inventory.get_by_role("checkbox", name=name, exact=True)).not_to_be_checked()
                expect(page.get_by_role("button", name="导入所选文件（1）")).to_be_enabled()
                page.locator("section").filter(has=inventory).get_by_role("button", name="取消选择").click()
                expect(inventory.locator("input:checked")).to_have_count(0)
                expect(page.get_by_role("button", name="导入所选文件", exact=False)).to_have_count(0)
                page.get_by_role("link", name="详情与版本").click()
                page.get_by_role("button", name="编辑元数据").click()
                page.get_by_label("年份").fill("2019")
                page.get_by_label("关键词（每行一个）").fill("phaseverified\nBERT")
                page.get_by_role("button", name="保存元数据").click()
                expect(page.get_by_text("元数据已保存。")).to_be_visible()
                assert page.request.get("/api/v1/search?q=phaseverified&mode=exact").json()["total"] == 1
                assert {"year": 2019, "count": 1} in page.request.get("/api/v1/stats").json()["yearly"]
                print("PASS real PDF drop, duplicate skip, failed file, real progress, batch, bulk selection, edit/search/stats", flush=True)
                check_discovery(page, feed)
                check_dashboard(page)
                page.close()
            with service(environment, work / "restarted.log") as backend, frontend(backend, work / "web-restarted.log") as origin:
                page = browser.new_page(base_url=origin)
                page.goto("/recommendations")
                page.get_by_role("button", name="订阅与研究兴趣管理").click()
                expect(page.get_by_label("兴趣 1", exact=True)).to_have_value(INTEREST)
                expect(page.get_by_label("订阅地址 1")).to_have_value(feed)
                page.get_by_role("navigation", name="文献发现视图").get_by_role("button", name="收藏", exact=True).click()
                expect(page.locator("article")).to_have_count(1)
                print("PASS restart retained settings, favorites and SQLite library", flush=True)
        finally:
            browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--feed", default=FEED, help="arXiv RSS or Atom URL for the discovery check")
    run(parser.parse_args().feed)
