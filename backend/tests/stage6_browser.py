"""Browser acceptance against a disposable library, real FastAPI, and the production build."""

import csv
import io
import json
import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit

import pymupdf
from playwright.sync_api import expect, sync_playwright

from stage1_smoke import HTTP, ROOT, service
from stage3_smoke import serve_fixtures


@contextmanager
def frontend(backend, log_path, *, port=None):
    if port is None:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    environment = os.environ | {"PAPER_SEARCH_BACKEND": backend.removesuffix("/api/v1")}
    with log_path.open("wb") as log:
        process = subprocess.Popen(
            ["node", "node_modules/vite/bin/vite.js", "preview", "--host", "127.0.0.1", "--strictPort", "--port", str(port)],
            cwd=ROOT / "frontend", env=environment, stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            for _ in range(150):
                if process.poll() is not None:
                    raise RuntimeError("Vite exited during startup")
                try:
                    with HTTP.open(origin, timeout=1):
                        break
                except URLError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("Vite did not start")
            yield origin
        except Exception:
            print(log_path.read_text(encoding="utf-8", errors="replace"))
            raise
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)


def original(version):
    with pymupdf.open() as document:
        document.new_page().insert_text((65, 90), f"FIRST PAGE OF VERSION {version}", fontsize=22)
        document.new_page().insert_text((65, 90), f"version{version}page2only", fontsize=26)
        document.set_metadata({"keywords": "Explainable AI"})
        return document.tobytes()


def search(page, term):
    page.goto("/search")
    exact = page.locator('[data-test="mode-exact"]')
    expect(exact).to_be_visible()
    if exact.get_attribute("aria-checked") != "true":
        exact.click()
    page.locator('#ps-search-q').fill(term)
    with page.expect_response(lambda response: urlsplit(response.url).path == "/api/v1/search"
                              and parse_qs(urlsplit(response.url).query).get("q") == [term]) as response:
        page.locator('[data-test="search-submit"]').click()
    return response.value.json()


def check_preview(page, paper_id, version, pdf):
    link = page.locator('[data-test="result-preview-link"]')
    path = f"/api/v1/papers/{paper_id}/versions/{version}/preview?page=2"
    link.click()
    expect(page.get_by_role("heading", name="命中预览")).to_be_visible()
    wait_for_preview(page, path)
    response = page.request.get(path)
    assert response.ok and response.headers["content-type"] == "image/png"
    with pymupdf.open(stream=pdf, filetype="pdf") as document:
        image = document[1].get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5), alpha=False)
        assert response.body() == image.tobytes("png")


def wait_for_preview(page, path):
    expect(page.locator(".library-preview img")).to_have_attribute("src", path + "&scale=2")
    page.wait_for_function("""() => {
      const image = document.querySelector('.library-preview img');
      return image?.complete && image.naturalWidth > 0;
    }""")


def check_reader(page, paper_id, version):
    def open_page(action, number):
        path = f"/api/v1/papers/{paper_id}/versions/{version}/preview?page={number}"
        action.click()
        wait_for_preview(page, path)

    open_page(page.get_by_role("link", name="阅读原文"), 1)
    expect(page.get_by_role("heading", name="原文阅读")).to_be_visible()
    previous = page.get_by_role("button", name="上一页")
    following = page.get_by_role("button", name="下一页")
    expect(previous).to_be_disabled()
    open_page(following, 2)
    expect(following).to_be_disabled()
    open_page(previous, 1)
    page.get_by_role("link", name="关闭阅读器").click()
    expect(page.get_by_role("heading", name="原文阅读")).to_have_count(0)


def assert_total(page, term, count):
    result = search(page, term)
    assert result["total"] == count, result
    if count == 0:
        expect(page.locator('[data-test="search-empty"]')).to_be_visible()
    return result


def topic_count(page, count):
    page.goto("/stats")
    row = page.get_by_role("row").filter(has=page.get_by_role("rowheader", name="倒排索引", exact=True))
    expect(row.get_by_role("cell").last).to_have_text(str(count))


def check_stats_and_benchmark(page):
    topic_count(page, 2)
    with page.expect_download() as downloaded:
        page.get_by_role("button", name="下载统计 CSV").click()
    assert downloaded.value.suggested_filename == "stats.csv"
    data = Path(downloaded.value.path()).read_text(encoding="utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(data)))
    assert {row["metric"] for row in rows} == {"hot_keywords", "authors", "yearly"}
    assert {"metric": "hot_keywords", "label": "倒排索引", "count": "2"} in rows
    with page.expect_response(lambda value: value.url.endswith("/api/v1/benchmarks/search"), timeout=180_000) as response:
        page.locator('[data-test="benchmark-run-btn"]').click()
    report = response.value.json()
    assert report["document_count"] == 10_000 and len(report["items"]) == 4
    assert all(row["same_ids"] for row in report["items"])
    expect(page.locator('[data-test="benchmark-row"]')).to_have_count(4)
    expect(page.locator('[data-test="benchmark-doc-count"]')).to_have_text("10,000 条")
    expect(page.locator('[data-test="benchmark-same-ids"]')).to_have_text(["一致"] * 4)
    print("PASS browser statistics CSV and benchmark", json.dumps(report, ensure_ascii=False))


def check_rss(page, config, feed_url):
    page.goto("/recommendations")
    expect(page.get_by_role("heading", name="RSS 推荐")).to_be_visible()
    expect(page.get_by_text("尚未更新")).to_be_visible()
    refresh = page.get_by_role("button", name="刷新推荐")
    with page.expect_response(lambda response: response.url.endswith("/recommendations/refresh")) as response:
        refresh.click()
    assert response.value.ok
    article = page.locator("article").filter(has=page.get_by_role("heading", name="学习排序与倒排索引"))
    expect(article.get_by_text("匹配关键词")).to_be_visible()
    expect(article.get_by_text("倒排索引", exact=True)).to_be_visible()
    expect(article.get_by_role("link", name="两页检索课件")).to_be_visible()
    stamp = page.locator('[data-test="rss-updated"] time').get_attribute("datetime")
    assert stamp is not None
    config.write_text(json.dumps([{"url": f"{feed_url}/disconnected.xml"}]), encoding="utf-8")
    with page.expect_response(lambda response: response.url.endswith("/recommendations/refresh")) as response:
        refresh.click()
    assert response.value.status == 503 and response.value.json()["error"]["code"] == "feed_unavailable"
    expect(page.get_by_role("alert")).to_contain_text("仍显示上次成功更新")
    expect(article).to_be_visible()
    expect(page.locator('[data-test="rss-updated"] time')).to_have_attribute("datetime", stamp)
    page.reload()
    expect(article).to_be_visible()
    expect(page.locator('[data-test="rss-updated"] time')).to_have_attribute("datetime", stamp)
    print("PASS browser RSS reasons, disconnected feed, cached list and timestamp")


def run():
    with TemporaryDirectory(prefix="stage6-browser-", dir=ROOT / "data") as temp, serve_fixtures() as feed_url:
        work = Path(temp)
        folder = work / "papers"
        folder.mkdir()
        pdf = folder / "两页检索课件.pdf"
        v1, v2 = original(1), original(2)
        pdf.write_bytes(v1)
        (folder / "neighbor.csv").write_text(
            "title,authors,year,keywords,abstract\n关联文献,合作作者,2025,倒排索引,浏览器验收\n", encoding="utf-8",
        )
        config = work / "feeds.json"
        config.write_text(json.dumps([{"url": f"{feed_url}/library.xml"}, {"url": f"{feed_url}/partner.xml"}]),
                          encoding="utf-8")
        environment = os.environ | {"PAPER_SEARCH_DB": str(work / "library.sqlite3"),
                                    "PAPER_SEARCH_RSS_FEEDS": str(config), "NO_PROXY": "localhost,127.0.0.1",
                                    "PYTHONPATH": str(ROOT / "backend/src"), "PYTHONUTF8": "1"}
        binding = json.loads(subprocess.check_output(
            [sys.executable, "-m", "paper_search", "bind-folder", str(folder)], env=environment,
        ))
        with service(environment, work / "backend.log") as backend, frontend(backend, work / "frontend.log") as origin:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="msedge", headless=True)
                try:
                    page = browser.new_page(base_url=origin, accept_downloads=True)
                    exercise(page, binding, pdf, v1, v2, config, feed_url)
                finally:
                    browser.close()


def import_selected(page, *names):
    for name in names:
        page.get_by_role("checkbox", name=name, exact=True).check()
    with page.expect_response(lambda value: value.url.endswith("/api/v1/imports/progress")) as response:
        page.get_by_role("button", name=f"导入所选文件（{len(names)}）").click()
    assert response.value.ok
    result = json.loads(response.value.text().splitlines()[-1])["result"]
    expect(page.get_by_role("heading", name="逐项导入结果")).to_be_visible()
    return result


def exercise(page, binding, pdf, v1, v2, config, feed_url):
    page.goto("/library")
    # Substitute only the OS dialog result. The binding itself exists in the temporary database.
    selection = "**/api/v1/folders/select"
    page.route(selection, lambda route: route.fulfill(json=binding))
    with page.expect_response(lambda value: value.url.endswith("/api/v1/folders/select")) as selected:
        page.get_by_role("button", name="更换资料目录").click()
    assert selected.value.request.method == "POST"
    expect(page.get_by_text(binding["display_path"], exact=True)).to_be_visible()
    expect(page.get_by_role("checkbox", name=pdf.name)).to_be_visible()
    page.unroute(selection)
    imported = import_selected(page, pdf.name, "neighbor.csv")
    paper_id = imported["items"][0]["paper_id"]
    neighbor = imported["items"][1]["paper_id"]
    assert imported["imported"] == 2
    print("PASS browser folder selection flow with substituted native dialog, real PDF/CSV imports")
    page.get_by_role("link", name=pdf.name).click()
    expect(page.get_by_role("region", name="文献资料").get_by_text("Explainable AI", exact=True)).to_be_visible()
    check_reader(page, paper_id, 1)
    print("PASS browser shows PDF keywords and opens page 1 and turns pages without downloading")
    page.get_by_role("button", name="编辑元数据").click()
    page.get_by_label("作者（每行一位）").fill("验收作者")
    page.get_by_label("关键词（每行一个）").fill("倒排索引")
    page.get_by_label("年份").fill("2026")
    page.get_by_label("摘要").fill("浏览器验收原始摘要")
    page.get_by_role("button", name="保存元数据").click()
    expect(page.get_by_text("元数据已保存。")).to_be_visible()
    assert assert_total(page, "version1page2only", 1)["items"][0]["version"] == 1
    check_preview(page, paper_id, 1, v1)
    expect(page.locator(f'[data-test="related-item-{neighbor}"]')).to_be_visible()
    pdf.write_bytes(v2)
    page.goto("/library")
    assert import_selected(page, pdf.name)["versioned"] == 1
    assert_total(page, "version1page2only", 0)
    assert assert_total(page, "version2page2only", 1)["items"][0]["version"] == 2
    with page.expect_download() as exported:
        page.locator('[data-test="export-csv-btn"]').click()
    assert exported.value.suggested_filename == "search-results.csv"
    assert "浏览器验收原始摘要" in Path(exported.value.path()).read_text(encoding="utf-8-sig")
    check_preview(page, paper_id, 2, v2)
    with page.expect_download() as downloaded:
        page.get_by_role("link", name="下载 V1 原件").click()
    assert Path(downloaded.value.path()).read_bytes() == v1
    print("PASS browser V1/V2 default search, page 2 render, related graph and V1 download")

    page.get_by_role("button", name="移入回收站", exact=True).click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text(pdf.name)
    with page.expect_response(lambda value: value.request.method == "DELETE") as deleted:
        dialog.get_by_role("button", name="确认移入回收站").click()
    assert deleted.value.status == 204
    assert not pdf.exists()
    assert_total(page, "version2page2only", 0)
    page.goto(f"/papers/{neighbor}")
    expect(page.locator('[data-test="related-isolated"]')).to_be_visible()
    topic_count(page, 1)
    page.goto("/trash")
    with page.expect_response(lambda value: value.url.endswith(f"/trash/{paper_id}/restore")) as restored:
        page.get_by_role("button", name="恢复 两页检索课件").click()
    assert restored.value.ok and restored.value.json()["version_count"] == 2
    assert pdf.read_bytes() == v2
    assert_total(page, "version2page2only", 1)
    page.goto(f"/papers/{neighbor}")
    expect(page.locator(f'[data-test="related-item-{paper_id}"]')).to_be_visible()
    print("PASS browser native recycle/restore and search, related graph and statistics updates")
    check_rss(page, config, feed_url)
    check_stats_and_benchmark(page)


if __name__ == "__main__":
    run()
