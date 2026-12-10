"""Exercise document lifecycle with real Windows recycling and a disposable SQLite library."""

import csv
import io
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from paper_search.database import Database
from paper_search.services.importer import Importer
from stage1_smoke import ROOT, expect_json as call, request, service


def exact(base, term):
    return call(base, f"/search?mode=exact&q={term}")["items"]


def snapshot_state(db: Database):
    with db.connect() as connection:
        papers = connection.execute("SELECT paper_id, title, deleted_at FROM papers ORDER BY paper_id")
        versions = connection.execute("SELECT paper_id, version, digest FROM versions ORDER BY paper_id, version")
        return [tuple(row) for row in papers], [tuple(row) for row in versions]


def recycle_bin_has(path):
    from win32com.client import Dispatch

    recycle_bin = Dispatch("Shell.Application").NameSpace(10)
    return any(Path(item.Name).stem == path.stem for item in recycle_bin.Items())


def check_metadata(base, paper_id):
    route = f"/papers/{paper_id}"
    updates = {"title": "Edited primary record", "authors": ["Test Author"], "year": 2026,
               "keywords": ["EditedKeyword"], "abstract": "editedmetadata"}
    for invalid in ({"title": " \t"}, {"authors": "Test Author"}, {"keywords": [42]},
                    {"year": True}, {"abstract": None}, {"version": 7}):
        assert call(base, route, invalid, method="PATCH", status=422)["error"]["code"] == "invalid_parameters"
    edited = call(base, route, updates, method="PATCH")
    listed = next(item for item in call(base, "/papers")["items"] if item["paper_id"] == paper_id)
    assert edited == call(base, route) and all(listed[key] == value for key, value in updates.items())
    assert (edited["version"], edited["version_count"]) == (1, 1)
    assert [hit["paper_id"] for hit in exact(base, "editedmetadata")] == [paper_id]
    assert call(base, "/stats")["yearly"] == [{"year": 2026, "count": 1}]
    cleared = call(base, route, {"year": None}, method="PATCH")
    assert cleared["year"] is None and cleared["keywords"] == ["EditedKeyword"]
    assert call(base, "/stats")["yearly"] == []
    print("PASS PATCH, invalid metadata, active search and statistics")


def check_version_update(base, paper_id, folder_id, original, v1, v2):
    sync = f"/folders/{folder_id}/sync"
    original.write_bytes(v2)
    assert call(base, sync, method="POST") == {"versioned": 1, "trashed": 0, "failed": 0, "failures": []}
    assert call(base, sync, method="POST") == {"versioned": 0, "trashed": 0, "failed": 0, "failures": []}
    route = f"/papers/{paper_id}"
    history = call(base, route + "/versions")["items"]
    assert [(item["version"], item["is_current"]) for item in history] == [(2, True), (1, False)]
    assert request(base, route + "/versions/1/file")[2] == v1
    assert request(base, route + "/file")[2] == v2
    assert call(base, route)["title"] == "Edited primary record"
    for version in (1, 2):
        code, media, png = request(base, route + f"/versions/{version}/preview?page=2")
        assert (code, media) == (200, "image/png") and png.startswith(b"\x89PNG\r\n\x1a\n")
    assert exact(base, "firstbodyterm") == []
    hit, = exact(base, "secondbodyterm")
    assert (hit["version"], hit["page"], hit["location"], hit["preview_url"]) == (
        2, 2, {"kind": "preview_page", "number": 2}, f"/api/v1{route}/versions/2/preview?page=2",
    )
    print("PASS sync V2, historical V1/V2 snapshots and previews, search version/location")


def check_platform_recycle(base, db, pending, original, v2, work):
    import win32file

    route = f"/papers/{pending}"
    restore = f"/trash/{pending}/restore"
    prior = snapshot_state(db)
    assert call(base, route + "?expected_version=1", method="DELETE", status=409)["error"]["code"] == "source_conflict"
    assert original.read_bytes() == v2 and snapshot_state(db) == prior
    original.write_text("Different content since user confirmation", encoding="utf-8")
    changed = call(base, route, method="DELETE", status=409)
    assert changed["error"]["code"] == "source_conflict"
    assert original.read_text(encoding="utf-8").startswith("Different content") and snapshot_state(db) == prior
    original.write_bytes(v2)
    held_open = win32file.CreateFile(str(original), win32file.GENERIC_READ, win32file.FILE_SHARE_READ,
                                    None, win32file.OPEN_EXISTING, win32file.FILE_ATTRIBUTE_NORMAL, None)
    try:
        blocked = call(base, route, method="DELETE", status=409)
        assert blocked["error"]["code"] == "recycle_failed"
        assert original.read_bytes() == v2 and snapshot_state(db) == prior
    finally:
        held_open.Close()
    assert request(base, route + "?expected_version=2", method="DELETE")[::2] == (204, b"")
    assert not original.exists() and recycle_bin_has(original)
    trashed, = call(base, "/trash")["items"]
    assert trashed["paper_id"] == pending and trashed["deleted_at"] and trashed["version_count"] == 2
    deleted_state = snapshot_state(db)
    assert request(base, route, method="DELETE")[0] == 204 and snapshot_state(db) == deleted_state
    assert call(base, route, status=404)["error"]["code"] == "paper_not_found"
    assert call(base, route + "/related", status=404)["error"]["code"] == "paper_not_found"
    assert request(base, route + "/versions/1/file")[0] == 404
    assert exact(base, "secondbodyterm") == [] and exact(base, "editedmetadata") == []
    assert call(base, "/stats")["hot_keywords"] == []
    original.write_text("occupying document", encoding="utf-8")
    assert call(base, restore, method="POST", status=409)["error"]["code"] == "source_conflict"
    assert original.read_text(encoding="utf-8") == "occupying document" and snapshot_state(db) == deleted_state
    original.rename(work / "conflicting-content.txt")
    restored = call(base, restore, method="POST")
    assert restored["version"] == restored["version_count"] == 2 and original.read_bytes() == v2
    assert call(base, restore, method="POST") == restored
    assert len(call(base, route + "/versions")["items"]) == 2 and call(base, "/trash")["total"] == 0
    assert exact(base, "secondbodyterm")[0]["paper_id"] == pending
    assert call(base, route + "/related")["nodes"][0]["paper_id"] == pending
    assert call(base, "/stats")["hot_keywords"] == [{"keyword": "EditedKeyword", "count": 1}]
    code, media, export = request(base, "/stats/export")
    assert (code, media) == (200, "text/csv") and b"hot_keywords,EditedKeyword,1" in export
    code, media, export = request(base, "/search/export?mode=exact&q=secondbodyterm")
    rows = list(csv.DictReader(io.StringIO(export.decode("utf-8-sig"))))
    assert (code, media, rows[0]["paper_id"], rows[0]["abstract"]) == (200, "text/csv", str(pending), "editedmetadata")
    print("PASS Windows Recycle Bin and repeated DELETE, stale source 409, restore conflict and recovery")


def check_external_sync(base, db, folder, folder_id, external_id, original, primary, primary_id, work):
    sync = f"/folders/{folder_id}/sync"
    restore = f"/trash/{external_id}/restore"
    moved = work / "outside-subfolder"
    original.parent.rename(moved)
    data = (moved / original.name).read_bytes()
    assert call(base, sync, method="POST") == {"versioned": 0, "trashed": 1, "failed": 0, "failures": []}
    assert [row["paper_id"] for row in call(base, "/trash")["items"]] == [external_id]
    assert not exact(base, "externalonlyterm") and snapshot_state(db)[0][-1][2] is not None

    offline = work / "offline-folder"
    before = snapshot_state(db)
    folder.rename(offline)
    try:
        assert call(base, sync, method="POST", status=503)["error"]["code"] == "folder_unavailable"
        assert snapshot_state(db) == before and exact(base, "secondbodyterm")[0]["paper_id"] == primary_id
    finally:
        offline.rename(folder)

    assert call(base, restore, method="POST")["paper_id"] == external_id and original.read_bytes() == data
    original.rename(work / "externally-moved.txt")
    assert call(base, sync, method="POST") == {"versioned": 0, "trashed": 1, "failed": 0, "failures": []}
    (work / "externally-moved.txt").rename(original)
    stat_before = original.stat()
    assert call(base, restore, method="POST")["version"] == 1
    assert original.stat().st_ino == stat_before.st_ino and exact(base, "externalonlyterm")

    original.rename(work / "obstructed-source.txt")
    original.mkdir()
    original_bytes = primary.read_bytes()
    primary.write_text("should not commit during failed scan", encoding="utf-8")
    try:
        before = snapshot_state(db)
        assert call(base, sync, method="POST", status=503)["error"]["code"] == "folder_unavailable"
        assert snapshot_state(db) == before
    finally:
        primary.write_bytes(original_bytes)
        original.rmdir()
        (work / "obstructed-source.txt").rename(original)
    print("PASS external move, missing parent restore, same-content restore, offline and failed-scan preservation")


def check_batch_rows(base, folder_id, carrier, work):
    csv_content = (b"title,authors,year,keywords,abstract\n"
                   b"Batch A,Author A,2023,recordalpha,oldrowterm\n"
                   b"Batch B,Author B,2024,recordbeta,otherrowterm\n")
    carrier.write_bytes(csv_content)
    query = {"folder_id": folder_id, "relative_paths": [carrier.name]}
    first, second = call(base, "/papers/import", query)["items"]
    first_id, second_id = first["paper_id"], second["paper_id"]
    route = f"/papers/{first_id}"
    call(base, route, {"abstract": "editedrowterm"}, method="PATCH")
    assert not exact(base, "oldrowterm")
    hit, = exact(base, "editedrowterm")
    assert hit["page"] is None and hit["location"] == {"kind": "record", "number": 1}
    assert request(base, route, method="DELETE")[0] == 204 and carrier.read_bytes() == csv_content
    assert exact(base, "editedrowterm") == [] and exact(base, "otherrowterm")[0]["paper_id"] == second_id
    again = call(base, "/papers/import", query)
    assert again["skipped"] == 2 and call(base, "/trash")["total"] == 1
    carrier.rename(work / "batch-moved.csv")
    assert call(base, f"/folders/{folder_id}/sync", method="POST") == {"versioned": 0, "trashed": 0, "failed": 0, "failures": []}
    assert call(base, f"/trash/{first_id}/restore", method="POST")["version"] == 1
    assert not carrier.exists() and exact(base, "editedrowterm")[0]["paper_id"] == first_id
    print("PASS structured-row edit/locate, single-row recycle/restore, carrier preserved")


def run():
    if os.name != "nt":
        raise SystemExit("本验收依赖原生 Windows 回收站，请在 Windows 上运行")
    with TemporaryDirectory(prefix="stage2-", dir=ROOT / "data") as temporary:
        work = Path(temporary)
        folder = work / "managed"
        (folder / "subfolder").mkdir(parents=True)
        original = folder / f"paper-search-test-{uuid4().hex}.txt"
        v1, v2 = b"First version\ffirstbodyterm", b"Second version\fsecondbodyterm"
        original.write_bytes(v1)
        external = folder / "subfolder" / "external.txt"
        external.write_bytes(b"externalonlyterm")
        db = Database(work / "library.sqlite3")
        db.initialize()
        folder_id = db.bind_folder(folder)["folder_id"]
        paper, = Importer(db).managed(folder_id, [original.name])
        assert paper["status"] == "imported"
        # Reproduce the populated first-stage schema before the server starts its migration.
        with db.connect(write=True) as connection:
            connection.execute("DROP TRIGGER trg_search_meta_papers_upd")
            connection.execute("ALTER TABLE papers DROP COLUMN deleted_at")
        context = os.environ | {"PAPER_SEARCH_DB": str(db.path), "PYTHONPATH": str(ROOT / "backend" / "src"),
                                "PYTHONUTF8": "1"}
        with service(context, work / "stage2-first.log") as base:
            paper_id = paper["paper_id"]
            assert request(base, f"/papers/{paper_id}/file")[2] == v1
            assert len(exact(base, "firstbodyterm")) == 1
            parent_id = db.bind_folder(work)["folder_id"]
            shared, = call(base, "/papers/import", {"folder_id": parent_id,
                           "relative_paths": [original.relative_to(work).as_posix()]})["items"]
            assert (shared["status"], shared["paper_id"], shared["version"]) == ("skipped", paper_id, 1)
            other, = call(base, "/papers/import", {"folder_id": folder_id,
                          "relative_paths": ["subfolder/external.txt"]})["items"]
            check_metadata(base, paper_id)
            check_version_update(base, paper_id, parent_id, original, v1, v2)
            check_platform_recycle(base, db, paper_id, original, v2, work)
            check_external_sync(base, db, folder, folder_id, other["paper_id"], external, original, paper_id, work)
            check_batch_rows(base, folder_id, folder / "batch.csv", work)
            expected = call(base, "/papers")
            assert expected["total"] == 4 and call(base, "/trash")["total"] == 0
        with service(context, work / "stage2-second.log") as base:
            assert call(base, "/papers") == expected and exact(base, "secondbodyterm")[0]["version"] == 2
            assert not exact(base, "firstbodyterm") and request(base, f"/papers/{paper_id}/versions/1/file")[2] == v1
        with db.connect() as connection:
            assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        print("PASS first-stage database migration and restart, 4 active records, 0 recycled records")


if __name__ == "__main__":
    run()
