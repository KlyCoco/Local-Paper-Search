"""Exercise the production reader with real images and deliberately reordered requests."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

import pymupdf
from playwright.sync_api import expect, sync_playwright

from paper_search.database import Database
from paper_search.services.importer import Importer
from stage1_smoke import ROOT, service
from stage6_browser import frontend, search


def document(title, pages, *, wrapped=False):
    with pymupdf.open() as pdf:
        pdf.set_metadata({"title": title, "keywords": "shared"})
        for n in range(1, pages + 1):
            page = pdf.new_page()
            page.insert_text((60, 80), f"{title} PAGE {n}")
            if wrapped and n == 2:
                page.insert_text((60, 130), "Working with hybrid\nintelligence in teams.")
        return pdf.tobytes()


def exercise(page, pid, other, versions):
    hit, = search(page, "hybrid intelligence")["items"]
    assert hit["page"] == 2 and hit["version"] == 2
    expect(page.locator("mark").filter(has_text="hybrid")).to_contain_text("intelligence")
    page.locator('[data-test="result-preview-link"]').click()
    expect(page.get_by_role("heading", name="命中预览")).to_be_visible()
    img = page.locator(".library-reader-viewport img")

    def path(n, zoom="2.5", v=2, paper=pid):
        return f"/api/v1/papers/{paper}/versions/{v}/preview?page={n}&scale={zoom}"

    def shown(n, zoom="2.5", v=2, paper=pid):
        expect(img).to_have_attribute("src", path(n, zoom, v, paper))
        page.wait_for_function("document.querySelector('.library-reader-viewport img')?.naturalWidth > 0")

    shown(2, "2")
    width = img.evaluate("i => i.naturalWidth")
    page.get_by_role("button", name="放大").click()
    shown(2)
    assert img.evaluate("i => i.naturalWidth") > width
    print(f"Search -> V2 p2. Zoom 100% -> 125%, {width}px -> {img.evaluate('i => i.naturalWidth')}px")
    expect(page.locator(".metadata-source").first).to_be_visible()
    for v, content in enumerate(versions, 1):
        href = page.get_by_role("link", name=f"下载 V{v} 原件").get_attribute("href")
        assert page.request.get(href).body() == content

    held = []
    delay_pages = {3, 5}
    seen = []
    def intercept(route):
        url = urlsplit(route.request.url)
        number = int(parse_qs(url.query)["page"][0])
        seen.append(number)
        if number in delay_pages and "/versions/2/" in url.path and f"/papers/{pid}/" in url.path:
            held.append(route)
        else:
            route.continue_()

    def wait_held():
        for _ in range(100):
            if held:
                return held.pop()
            page.wait_for_timeout(20)
        raise AssertionError("Expected a delayed image request")

    page.route("**/preview?*", intercept)
    nxt = page.get_by_role("button", name="下一页")
    nxt.click()
    old = wait_held()
    shown(2)
    nxt.click()
    shown(4)
    old.fulfill(response=page.request.get(old.request.url))
    shown(4)
    slider = page.get_by_role("slider", name="页码滑块")
    before = len(seen)
    slider.evaluate("""el => { for (const value of [5, 6]) {
        el.value = value; el.dispatchEvent(new Event('input', {bubbles:true})); } }""")
    shown(4)
    assert len(seen) == before
    slider.dispatch_event("change")
    shown(6)
    assert seen[before:] == [6]

    def jump(n):
        page.get_by_role("spinbutton", name="目标页码").fill(str(n))
        page.get_by_role("button", name="跳页").click()

    jump(5)
    failed = wait_held()
    failed.abort()
    expect(page.get_by_role("button", name="重试")).to_be_visible()
    shown(6)
    page.get_by_role("button", name="重试").click()
    retry = wait_held()
    retry.fulfill(response=page.request.get(retry.request.url))
    shown(5)
    delay_pages.add(1)
    jump(1)
    old = wait_held()
    page.get_by_role("link", name="预览 V1 原件").click()
    shown(1, v=1)
    expect(slider).to_have_attribute("max", "2")
    old.fulfill(response=page.request.get(old.request.url))
    shown(1, v=1)
    delay_pages.remove(1)
    page.get_by_role("link", name="阅读原文").click()
    shown(1)
    page.get_by_role("button", name="放大").click()
    shown(1, "3")
    jump(3)
    old = wait_held()
    page.locator(f'[data-test="related-item-{other}"]').click()
    page.get_by_role("link", name="阅读原文").click()
    shown(1, "2", v=1, paper=other)
    old.fulfill(response=page.request.get(old.request.url))
    page.wait_for_timeout(150)
    shown(1, "2", v=1, paper=other)
    print("PASS rapid paging, slider, direct jump, failed image/retry, late V2 and late other-paper responses")


def run():
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        root = Path(tmp)
        folder = root / "docs"
        folder.mkdir()
        db = Database(root / "library.sqlite3")
        db.initialize()
        bound = db.bind_folder(folder)["folder_id"]
        importer = Importer(db)
        versions = [document("Reader sample", 2), document("Reader sample", 6, wrapped=True)]
        for content in versions:
            (folder / "paper.pdf").write_bytes(content)
            item, = importer.managed(bound, ["paper.pdf"])
        pid = item["paper_id"]
        (folder / "other.pdf").write_bytes(document("Related paper", 2))
        other, = importer.managed(bound, ["other.pdf"])
        env = os.environ | {"PAPER_SEARCH_DB": str(db.path), "PYTHONPATH": str(ROOT / "backend/src")}
        with service(env, root / "backend.log") as api, frontend(api, root / "frontend.log") as origin:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            try:
                exercise(browser.new_page(base_url=origin), pid, other["paper_id"], versions)
            finally:
                browser.close()


if __name__ == "__main__":
    run()
