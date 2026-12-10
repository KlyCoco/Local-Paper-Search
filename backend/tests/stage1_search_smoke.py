"""Verify import, current-version search, PDF preview and CSV over loopback HTTP."""

import argparse
import csv
import io
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

import pymupdf
from pptx import Presentation

from paper_search.database import Database
from stage1_smoke import HTTP, ROOT, expect_json, multipart, request, service, write_samples


def check_export(base, filters, expected_ids):
    route = "/search/export?" + urlencode(filters)
    with HTTP.open(base + route, timeout=10) as response:
        assert response.status == 200
        assert response.headers.get_content_type() == "text/csv"
        assert response.headers.get_content_charset() == "utf-8"
        assert response.headers.get_filename() == "search-results.csv"
        reader = csv.DictReader(io.StringIO(response.read().decode("utf-8")))
        assert reader.fieldnames == ["paper_id", "title", "authors", "year", "keywords", "abstract", "score"]
        rows = list(reader)
    assert [int(row["paper_id"]) for row in rows] == expected_ids, (route, rows)
    print(f"GET {route} -> 200 text/csv; paper_ids={expected_ids}")
    return rows


def run(preview_output: Path | None = None, *, slides: bool = False) -> None:
    with TemporaryDirectory(prefix="stage1-search-", dir=ROOT / "data") as temporary:
        work = Path(temporary)
        samples = work / "fixtures"
        samples.mkdir()
        write_samples(samples, None)
        original_path = samples / ("课件.pptx" if slides else "扫描.pdf")
        term = "SECOND" if slides else "SCANNED"
        old_term = "FIRST" if slides else "NATIVE"
        kind = "slide" if slides else "pdf_page"
        database = Database(work / "library.sqlite3")
        environment = os.environ | {
            "PAPER_SEARCH_DB": str(database.path),
            "PYTHONPATH": str(ROOT / "backend" / "src"),
            "PYTHONUTF8": "1",
        }
        binding = json.loads(subprocess.check_output(
            [sys.executable, "-m", "paper_search", "bind-folder", str(samples)], env=environment,
        ))
        payload = {"folder_id": binding["folder_id"], "relative_paths": [original_path.name]}
        with service(environment, work / "uvicorn.log") as base:
            assert expect_json(base, "/search") == {"items": [], "total": 0, "page": 1, "page_size": 20}
            batch = expect_json(base, "/papers/import", payload, timeout=120)
            assert batch["imported"] == 1, batch
            paper_id = batch["items"][0]["paper_id"]
            filters = {"q": term, "mode": "exact"}
            route = "/search?" + urlencode(filters | {"page_size": 1})
            original = expect_json(base, route)
            assert original["total"] == 1, original
            assert (original["items"][0]["paper_id"], original["items"][0]["version"]) == (paper_id, 1), original
            old_words = "/search?" + urlencode(filters | {"q": old_term})
            assert expect_json(base, old_words)["total"] == 1

            if slides:
                deck = Presentation(original_path)
                deck.slides[0].shapes.title.text = "REVISED TEXT PAGE"
                deck.save(original_path)
            else:
                with pymupdf.open(original_path) as source, pymupdf.open() as revised:
                    assert len(source) == 2
                    revised.new_page().insert_text((60, 72), "REVISED TEXT PAGE", fontsize=22)
                    revised.insert_pdf(source, from_page=1, to_page=1)
                    revised_pdf = revised.tobytes()
                original_path.write_bytes(revised_pdf)
            updated = expect_json(base, "/papers/import", payload, timeout=120)
            assert updated["versioned"] == 1, updated
            assert (updated["items"][0]["paper_id"], updated["items"][0]["version"]) == (paper_id, 2), updated
            assert expect_json(base, old_words)["total"] == 0

            detail = expect_json(base, f"/papers/{paper_id}")["text_segments"]
            assert [segment["page"] for segment in detail if term in segment["text"]] == [2], detail
            result = expect_json(base, route)
            assert result["total"] == 1 and len(result["items"]) == 1, result
            hit = result["items"][0]
            assert (hit["paper_id"], hit["version"], hit["page"]) == (paper_id, 2, 2), hit
            assert hit["location"] == {"kind": kind, "number": 2}, hit
            assert term in hit["snippet"] and term in hit["matched_terms"], hit
            assert hit["preview_url"] == f"/api/v1/papers/{paper_id}/versions/2/preview?page=2", hit
            print(f"GET {route} -> 200 " + json.dumps(hit, ensure_ascii=False))

            code, media, preview = request(base.removesuffix("/api/v1"), hit["preview_url"])
            assert (code, media) == (200, "image/png"), (code, media)
            version_two_pdf = database.preview(paper_id, 2, 2) if slides else revised_pdf
            with pymupdf.open(stream=version_two_pdf, filetype="pdf") as source:
                second_page = source[1]
                scale = min(1.5, 1600 / max(second_page.rect.width, second_page.rect.height))
                matrix = pymupdf.Matrix(scale, scale)
                if slides:
                    assert "REVISED TEXT PAGE" in source[0].get_text()
                    assert "SECOND SLIDE" in second_page.get_text()
                second = second_page.get_pixmap(matrix=matrix, alpha=False)
                assert preview == second.tobytes("png")
                assert preview != source[0].get_pixmap(matrix=matrix, alpha=False).tobytes("png")
            print(f"GET {hit['preview_url']} -> 200 image/png {second.width}x{second.height}, matches original page 2")
            check_export(base, filters, [paper_id])
            print(f"GET {old_words} -> total 0 after V2 import")
            if slides:
                metadata = {"authors": ["课件作者"], "year": 2025, "keywords": ["课件定位"], "abstract": "课件保存摘要"}
                expect_json(base, f"/papers/{paper_id}", metadata, method="PATCH")
                deck_filters = filters | {"author": "课件作者", "keyword": "课件定位", "year_from": 2025}
                deck_page = expect_json(base, "/search?" + urlencode(deck_filters | {"page_size": 1}))
                assert [item["paper_id"] for item in deck_page["items"]] == [paper_id], deck_page
                assert check_export(base, deck_filters, [paper_id])[0]["abstract"] == metadata["abstract"]

            # Add two hits and one control for each structured filter.
            carrier = (
                "title,authors,year,keywords,abstract\n"
                f"甲文,甲,2024,索引,{term} 第一条摘要\n"
                f"乙文,甲,2025,索引,{term} 第二条摘要\n"
                f"丙文,乙,2024,索引,{term} 作者不同\n"
                f"丁文,甲,2023,索引,{term} 年份不同\n"
                f"戊文,甲,2024,目录,{term} 关键词不同\n"
            )
            body, content_type = multipart(("filters.csv", carrier.encode("utf-8")))
            code, _, upload = request(base, "/papers/import", body=body, content_type=content_type)
            assert code == 200 and upload["imported"] == 5, upload
            expected_ids = [item["paper_id"] for item in upload["items"][:2]]
            combined = filters | {"keyword": "索引", "author": "甲", "year_from": 2024, "year_to": 2025}
            for page, expected_id in enumerate(expected_ids, 1):
                route = "/search?" + urlencode(combined | {"page": page, "page_size": 1})
                listed = expect_json(base, route)
                assert listed["total"] == 2 and [item["paper_id"] for item in listed["items"]] == [expected_id], listed
                print(f"GET {route} -> 200 total=2, paper_ids={[expected_id]}")
            rows = check_export(base, combined | {"page_size": 1}, expected_ids)
            assert [row["abstract"] for row in rows] == [f"{term} 第一条摘要", f"{term} 第二条摘要"], rows

            deleted_id = expected_ids[0]
            assert request(base, f"/papers/{deleted_id}", method="DELETE")[0] == 204
            active = expect_json(base, "/search?" + urlencode(combined))
            remaining_ids = expected_ids[1:]
            assert active["total"] == 1 and [item["paper_id"] for item in active["items"]] == remaining_ids, active
            print(f"DELETE /papers/{deleted_id} -> 204; search returns {remaining_ids}")
            check_export(base, combined, remaining_ids)

            if slides:
                original_path.rename(work / original_path.name)
                sync = f"/folders/{binding['folder_id']}/sync"
                assert expect_json(base, sync, method="POST") == {
                    "versioned": 0, "trashed": 1, "failed": 0, "failures": [],
                }
                assert expect_json(base, "/search?" + urlencode(deck_filters))["total"] == 0
                check_export(base, deck_filters, [])
                assert request(base.removesuffix("/api/v1"), hit["preview_url"])[0] == 404
                print(f"POST {sync} -> removed courseware {paper_id} from search and export; preview returns 404")

            for route in ("/search?mode=invalid", "/search?page_size=101",
                          "/search?year_from=2025&year_to=2024", "/search/export?year_from=2025&year_to=2024"):
                error = expect_json(base, route, status=422)
                assert error["error"]["code"] == "invalid_query", error
            print("Invalid mode, page size and reversed year ranges -> 422 invalid_query")

    if preview_output is not None:
        preview_output.write_bytes(preview)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview-output", type=Path, help="save the PNG returned by preview_url")
    parser.add_argument("--slides", action="store_true", help="use the source PPTX fixture and LibreOffice")
    args = parser.parse_args()
    run(args.preview_output, slides=args.slides)
