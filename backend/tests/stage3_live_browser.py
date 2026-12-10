"""Exercise the real arXiv feed and link in Edge against a disposable library."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

from stage1_smoke import ROOT, service
from stage6_browser import frontend, import_selected

PAPER_URL = "https://arxiv.org/pdf/2005.11401"
PAPER_TITLE = "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks"
REFRESH_PATH = "/api/v1/recommendations/refresh"


def refresh(page):
    with page.expect_response(lambda response: response.url.endswith(REFRESH_PATH), timeout=30_000) as response:
        page.get_by_role("button", name="刷新推荐").click()
    return response.value


def check_online(page, binding, filename):
    with page.expect_response(lambda response: response.url.endswith(REFRESH_PATH), timeout=30_000) as first:
        page.goto("/recommendations")
    latest = first.value.json()
    assert first.value.ok and latest["mode"] == "latest" and latest["items"], latest
    assert all(item["relevance"] is None for item in latest["items"])
    expect(page.locator("article")).to_have_count(len(latest["items"]))
    expect(page.get_by_text("当前显示订阅源的最新论文", exact=False)).to_be_visible()
    print(f"PASS empty library shows {len(latest['items'])} live arXiv articles", flush=True)

    page.goto("/library")
    # Use the directory registered by the CLI. Import itself still uses the browser controls.
    page.evaluate("binding => sessionStorage.setItem('paper-search-managed-folder', JSON.stringify(binding))", binding)
    page.reload()
    imported = import_selected(page, filename)
    assert imported["imported"] == 1, imported
    paper_id = imported["items"][0]["paper_id"]
    record = page.request.get(f"/api/v1/papers/{paper_id}").json()
    assert PAPER_TITLE == record["title"] and record["abstract"], record
    print(f"PASS imported arXiv 2005.11401 through the browser: {record['title']}", flush=True)

    page.get_by_role("link", name="RSS 推荐").click()
    response = refresh(page)
    report = response.json()
    assert response.ok and report["mode"] == "personalized" and report["items"], report
    items = report["items"]
    assert len({item["url"] for item in items}) == len(items)
    assert [item["relevance"] for item in items] == sorted((item["relevance"] for item in items), reverse=True)
    topical = {"retrieval", "retrieval-augmented", "rag"}
    match = next((item for item in items[:5] if topical.intersection(item["matched_keywords"])), None)
    assert match, [(item["title"], item["relevance"], item["matched_keywords"]) for item in items[:5]]
    assert match["related_papers"][0]["paper_id"] == paper_id and match["title"] != PAPER_TITLE
    assert match["authors"] and match["categories"] and match["abstract"] and match["published_at"]
    article = page.locator("article").filter(has=page.get_by_role("heading", name=match["title"], exact=True))
    expect(article.get_by_role("heading")).to_have_text(match["title"])
    expect(article.get_by_text("相关度", exact=False)).to_be_visible()
    expect(article.get_by_text("匹配关键词")).to_be_visible()
    expect(article.get_by_text(match["reason"])).to_be_visible()
    expect(article.get_by_role("link", name=PAPER_TITLE)).to_be_visible()
    link = article.get_by_role("link", name="查看原文")
    expect(link).to_have_attribute("href", match["url"])
    with page.expect_popup() as clicked:
        link.click()
    popup = clicked.value
    try:
        expect(popup.locator("h1.title")).to_contain_text(match["title"][:45], timeout=25_000)
        assert popup.url == match["url"], popup.url
    finally:
        popup.close()
    print("PASS personalized live result and original arXiv page " + json.dumps({
        key: match[key] for key in ("title", "url", "relevance", "matched_keywords", "published_at", "categories")
    }, ensure_ascii=False), flush=True)
    print(f"PASS returned {len(items)} unique ranked documents at {report['updated_at']}; match #{items.index(match) + 1}",
          flush=True)
    return report


def check_offline(page, report):
    page.goto("/recommendations")
    stamp = page.locator('[data-test="rss-updated"] time')
    expect(stamp).to_have_attribute("datetime", report["updated_at"])
    titles = [item["title"] for item in report["items"]]
    expect(page.locator("article h2")).to_have_text(titles)
    response = refresh(page)
    assert response.status == 503 and response.json()["error"]["code"] == "feed_unavailable", response.text()
    expect(page.get_by_role("alert")).to_contain_text("仍显示上次成功更新")
    expect(page.locator("article h2")).to_have_text(titles)
    expect(stamp).to_have_attribute("datetime", report["updated_at"])
    page.reload()
    expect(page.locator("article h2")).to_have_text(titles)
    expect(stamp).to_have_attribute("datetime", report["updated_at"])
    print("PASS external network unavailable, cache survives restart, refresh failure and reload", flush=True)

    paper_id = report["items"][0]["related_papers"][0]["paper_id"]
    # A numeric-only title and empty metadata yield an empty TF-IDF vector.
    patched = page.request.patch(f"/api/v1/papers/{paper_id}",
                                 data={"title": "999999999901", "abstract": "", "keywords": []})
    assert patched.ok, patched.text()
    page.reload()
    expect(page.get_by_text("暂无与当前文献库匹配的文章。")).to_be_visible()
    expect(page.locator("article")).to_have_count(0)
    print("PASS local metadata changes update the cached recommendations and empty state", flush=True)


def run():
    expect.set_options(timeout=20_000)
    with TemporaryDirectory(prefix="rss-live-", dir=ROOT / "data") as temporary, sync_playwright() as playwright:
        work = Path(temporary)
        folder = work / "papers"
        folder.mkdir()
        paper = folder / "2005.11401.pdf"
        with urlopen(PAPER_URL, timeout=15) as response:
            content = response.read()
        assert content.startswith(b"%PDF-"), "arXiv did not return the original PDF"
        paper.write_bytes(content)
        environment = os.environ | {"PAPER_SEARCH_DB": str(work / "library.sqlite3"),
                                    "PYTHONPATH": str(ROOT / "backend/src"), "PYTHONUTF8": "1",
                                    "NO_PROXY": "localhost,127.0.0.1"}
        environment.pop("PAPER_SEARCH_RSS_FEEDS", None)
        binding = json.loads(subprocess.check_output(
            [sys.executable, "-m", "paper_search", "bind-folder", str(folder)], env=environment,
        ))
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        try:
            with service(environment, work / "online.log") as backend, frontend(backend, work / "vite-online.log") as origin:
                page = browser.new_page(base_url=origin)
                page.set_default_timeout(15_000)
                report = check_online(page, binding, paper.name)
                page.close()

            # Restrict only the backend process's public-network egress; localhost stays accessible.
            blocked_proxy = "http://127.0.0.1:1"
            offline = environment | {"HTTP_PROXY": blocked_proxy, "HTTPS_PROXY": blocked_proxy}
            with service(offline, work / "offline.log") as backend, frontend(backend, work / "vite-offline.log") as origin:
                page = browser.new_page(base_url=origin)
                check_offline(page, report)
        finally:
            browser.close()


if __name__ == "__main__":
    run()
