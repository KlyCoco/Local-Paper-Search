"""Exercise batch selection, tags and Windows recycling through the production UI."""

import csv
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

from paper_search.database import Database
from paper_search.services.importer import Importer
from stage1_smoke import ROOT, service
from stage2_smoke import recycle_bin_has
from stage6_browser import frontend


def check_tags(page):
    for pid in (1, 2, 3):
        page.goto(f"/papers/{pid}")
        neighbors = page.locator('[data-test="related-list"] li')
        expect(neighbors).to_have_count(2)
        assert {int(i) for i in neighbors.evaluate_all("els => els.map(el => el.dataset.paperId)")} == {1, 2, 3} - {pid}
        expect(neighbors.locator('[data-test="related-row-weight"]')).to_have_text(["共享 1 词"] * 2)
    page.goto("/search")
    for keyword in ["GNN", "gnn", " ＧｎＮ "]:
        page.get_by_label("关键词（完整匹配）").fill(keyword)
        with page.expect_response(lambda r: urlsplit(r.url).path == "/api/v1/search"
                                  and parse_qs(urlsplit(r.url).query).get("keyword") == [keyword.strip()]) as response:
            page.locator('[data-test="search-submit"]').click()
        assert response.value.json()["total"] == 3
        cards = page.locator("article[data-paper-id]")
        expect(cards).to_have_count(3)
        assert {int(i) for i in cards.evaluate_all("els => els.map(el => el.dataset.paperId)")} == {1, 2, 3}
    page.goto("/stats")
    expect(page.get_by_role("img", name="关键词热度").locator("svg")).to_have_count(1)
    expect(page.get_by_role("img", name="文件类型分布").locator("svg")).to_have_count(1)
    row = page.get_by_role("rowheader", name="GNN", exact=True).locator("..")
    expect(row.get_by_role("cell")).to_have_text("3")
    with page.expect_download() as exported:
        page.get_by_role("button", name="下载统计 CSV").click()
    with exported.value.path().open(encoding="utf-8-sig", newline="") as saved:
        values = [r for r in csv.reader(saved) if r[0] == "hot_keywords"]
    assert ["hot_keywords", "GNN", "3"] in values
    assert sum(r[1].casefold() == "gnn" for r in values) == 1
    print("PASS GNN/GNN/gnn: two neighbors each, 3 filtered hits, one chart/table/export row with count 3")


def check_scope(page, db):
    page.goto("/library")
    papers = page.get_by_role("region", name="已入库文献")
    checked = papers.locator('tbody input:checked')
    papers.get_by_role("button", name="全选当前页").click()
    expect(checked).to_have_count(20)
    papers.get_by_role("button", name="下一页文献").click()
    expect(papers.get_by_text("第 2 页 · 已选 0", exact=False)).to_be_visible()
    expect(checked).to_have_count(0)
    expect(papers.get_by_role("button", name="批量移入回收站")).to_be_disabled()
    papers.get_by_role("checkbox", name="选择文献 Entry 21 #21", exact=True).check()
    papers.get_by_label("追加标签", exact=True).fill("Review；review;Second")
    papers.get_by_role("button", name="批量追加标签").click()
    results = papers.get_by_role("region", name="逐篇操作结果")
    expect(results.get_by_role("listitem")).to_have_count(1)
    expect(results).to_contain_text("#21 Entry 21 · 成功")
    assert db.detail(21)["keywords"] == ["Review", "Second"]
    found = page.request.get("/api/v1/search", params={"keyword": "Review"}).json()["items"]
    assert [item["paper_id"] for item in found] == [21]
    assert "Review; Second" in db.detail(21)["text_segments"][0]["text"]
    papers.get_by_role("button", name="全选当前页").click()
    papers.get_by_label("文献类型").select_option("file")
    expect(checked).to_have_count(0)
    expect(papers.get_by_text("第 1 页 · 已选 0 / 2 篇")).to_be_visible()
    papers.get_by_role("button", name="全选当前页").click()
    papers.get_by_role("button", name="取消选择").click()
    expect(checked).to_have_count(0)
    print("PASS selecting 20, changing page, tagging only #21, changing kind and clearing selection")


def check_directory(page):
    checklist = page.locator(".inventory-row")
    checked = checklist.locator("input:checked")
    all_files = page.get_by_role("button", name="全选当前列表")
    new_files = page.get_by_role("button", name="全选未导入文件")
    all_files.click()
    expect(checked).to_have_count(7)
    new_files.click()
    expect(checked).to_have_count(2)
    assert set(checked.evaluate_all("els => els.map(el => el.value)")) == {"fresh-a.txt", "fresh-b.txt"}
    for state, status in [("partial", "部分导入"), ("failed", "导入失败"), ("needs_update", "待更新")]:
        page.get_by_label("文件状态").select_option(state)
        expect(checklist).to_have_count(1)
        expect(checklist.locator('[data-test="file-state"]')).to_have_text(status)
        expect(checked).to_have_count(0)
        all_files.click()
        expect(checked).to_have_count(1)
        new_files.click()
        expect(checked).to_have_count(0)
    page.reload()
    expect(page.get_by_label("文件状态")).to_have_value("needs_update")
    page.get_by_label("文件状态").select_option("not_imported")
    new_files.click()
    with page.expect_response(lambda r: r.url.endswith("/imports/progress")) as imported:
        page.get_by_role("button", name="导入所选文件（2）").click()
    assert imported.value.ok
    expect(checklist).to_have_count(0)
    expect(page.get_by_label("查看导入批次")).to_be_visible()
    print("PASS scoped directory selection, partial/failed/changed filters, reload and streaming two new files")


def check_drop(page):
    transfer = page.evaluate_handle("""() => {
      const data = new DataTransfer();
      for (const name of ['drag-1.txt', 'drag-2.txt']) data.items.add(new File([name], name));
      return data;
    }""")
    with page.expect_response("**/api/v1/imports/progress") as response:
        page.locator(".library-drop").dispatch_event("drop", {"dataTransfer": transfer})
    events = [json.loads(line) for line in response.value.text().splitlines()]
    assert [e["current"] for e in events if e.get("current")] == ["drag-1.txt", "drag-2.txt"]
    assert [e["done"] for e in events if "done" in e and not e.get("current")] == [1, 2]
    assert events[-1]["result"]["imported"] == 2
    expect(page.get_by_label("查看导入批次")).to_contain_text("最近一次")
    print("PASS two dropped files, two stream completions and saved history")


def check_recycling(page, db, folder, safe, changed, carrier):
    papers = page.get_by_role("region", name="已入库文献")
    papers.get_by_label("标题、作者或文件名").fill("Batch")
    papers.get_by_label("文献类型").select_option("")
    expect(papers.locator("tbody tr")).to_have_count(3)
    papers.get_by_role("button", name="全选当前页").click()
    papers.get_by_role("button", name="批量移入回收站").click()
    confirm = papers.get_by_role("region", name="确认批量回收")
    expect(confirm).to_contain_text("确认回收 3 篇")
    expect(confirm).to_contain_text(safe.as_posix())
    expect(confirm).to_contain_text("仅回收库内记录，保留源文件")
    confirm.get_by_role("button", name="取消回收").click()
    assert safe.read_bytes() == b"safe fixture" and db.list_trash(1, 100)["total"] == 0
    papers.get_by_role("button", name="批量移入回收站").click()
    with page.expect_response(lambda r: r.url.endswith("/batch/trash")) as batch:
        confirm.get_by_role("button", name="确认移入回收站").click()
    items = batch.value.json()["items"]
    assert [item.get("original_action", item.get("code")) for item in items] == ["record_only", "recycled", "source_conflict"]
    results = papers.get_by_role("region", name="逐篇操作结果")
    expect(results.get_by_role("listitem")).to_have_count(3)
    expect(results).to_contain_text("成功 2 · 跳过 0 · 失败 1")
    expect(results.get_by_role("button", name="重试此篇")).to_have_count(1)
    assert not safe.exists() and recycle_bin_has(safe)
    assert changed.read_bytes() == b"external revision"
    assert (folder / "records.csv").read_bytes() == carrier
    assert {row["paper_id"] for row in db.list_trash(1, 100)["items"]} == {item["paper_id"] for item in items[:2]}
    assert db.detail(items[2]["paper_id"])["version"] == 1
    changed.write_bytes(b"initial fixture")
    results.get_by_role("button", name="重试此篇").click()
    expect(confirm).to_contain_text("确认回收 1 篇")
    expect(confirm).to_contain_text(changed.as_posix())
    with page.expect_response(lambda r: r.url.endswith("/batch/trash")) as retry:
        confirm.get_by_role("button", name="确认移入回收站").click()
    retried, = retry.value.json()["items"]
    assert retried["paper_id"] == items[2]["paper_id"] and retried["original_action"] == "recycled"
    expect(results).to_contain_text("成功 3 · 跳过 0 · 失败 0")
    assert not changed.exists() and recycle_bin_has(changed)
    for item in items:
        assert page.request.post(f"/api/v1/trash/{item['paper_id']}/restore").ok
    assert safe.read_bytes() == b"safe fixture" and changed.read_bytes() == b"initial fixture"
    assert (folder / "records.csv").read_bytes() == carrier
    assert db.list_trash(1, 100)["total"] == 0
    print("PASS mixed batch: record retained carrier, safe original in Windows recycle bin, external edit protected; one retry, all restored")


def check_stale_confirmation(page, db, changed, fid):
    page.reload()
    papers = page.get_by_role("region", name="已入库文献")
    target = papers.get_by_role("checkbox", name="选择文献 " + changed.stem)
    target.check()
    papers.get_by_role("button", name="批量移入回收站").click()
    confirm = papers.get_by_role("region", name="确认批量回收")
    expect(confirm).to_contain_text("V1")
    changed.write_bytes(b"approved later version")
    imported = page.request.post("/api/v1/papers/import", data={"folder_id": fid, "relative_paths": [changed.name]})
    updated, = imported.json()["items"]
    assert updated["version"] == 2
    for attempt in range(2):
        if attempt:
            papers.get_by_role("button", name="重试此篇").click()
            expect(confirm).to_contain_text("V1")
        with page.expect_response("**/api/v1/papers/batch/trash") as reply:
            confirm.get_by_role("button", name="确认移入回收站").click()
        result, = reply.value.json()["items"]
        assert reply.value.request.post_data_json["items"][0]["expected_version"] == 1
        assert result["status"] == "failed" and result["code"] == "source_conflict"
        expect(papers.get_by_role("region", name="逐篇操作结果")).to_contain_text("文献已经切换版本")
    assert changed.read_bytes() == b"approved later version"
    assert db.detail(updated["paper_id"])["version"] == 2
    print("PASS old V1 confirmation and single-item retry both protect the live V2 file")


def run():
    with TemporaryDirectory(prefix="paper-batch-") as tmp, sync_playwright() as pw:
        root = Path(tmp)
        folder = root / "papers"
        folder.mkdir()
        db = Database(root / "library.sqlite3")
        db.initialize()
        fid = db.bind_folder(folder)["folder_id"]
        importer = Importer(db)
        header = "title,authors,year,keywords,abstract\n"
        tags = ["GNN", "GNN", "gnn", "Graph Neural Network"]
        entries = [f"Entry {n},,,{tags[n - 1] if n <= len(tags) else ''}," for n in range(1, 23)]
        carrier = (header + "\n".join(entries + ["Batch record,,,,"])).encode()
        (folder / "records.csv").write_bytes(carrier)
        safe = folder / f"Batch-safe-{uuid4().hex}.txt"
        changed = folder / f"Batch-changed-{uuid4().hex}.txt"
        safe.write_bytes(b"safe fixture")
        changed.write_bytes(b"initial fixture")
        (folder / "partial.csv").write_text(header + "Partial row,,,,\n,,,,", encoding="utf8")
        (folder / "bad.pdf").write_bytes(b"invalid")
        importer.managed(fid, ["records.csv", safe.name, changed.name, "partial.csv", "bad.pdf"])
        changed.write_bytes(b"external revision")
        for name in ["fresh-a.txt", "fresh-b.txt"]:
            (folder / name).write_text(name, encoding="utf8")
        env = os.environ | {"PAPER_SEARCH_DB": str(db.path), "PYTHONPATH": str(ROOT / "backend/src")}
        with service(env, root / "api.log") as api, frontend(api, root / "frontend.log") as origin:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            try:
                page = browser.new_page(base_url=origin)
                check_tags(page)
                check_scope(page, db)
                check_directory(page)
                check_drop(page)
                check_recycling(page, db, folder, safe, changed, carrier)
                check_stale_confirmation(page, db, changed, fid)
            finally:
                browser.close()


if __name__ == "__main__":
    run()
