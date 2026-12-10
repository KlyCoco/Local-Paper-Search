import os
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf

from paper_search.database import Database
from paper_search.services.extraction import render_preview
from stage1_smoke import ROOT, expect_json, request, service


def png_dimensions(png_bytes: bytes) -> tuple[int, int]:
    assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n", "Not a valid PNG"
    width, height = struct.unpack(">II", png_bytes[16:24])
    return width, height


def make_dense_pdf(page_count: int, version_label: str) -> bytes:
    with pymupdf.open() as document:
        for idx in range(1, page_count + 1):
            page = document.new_page(width=595, height=842)  # A4
            page.insert_text(
                (48, 52),
                f"{version_label} - PAGE {idx:02d} OF {page_count:02d} - DENSE TECHNICAL DOCUMENT",
                fontsize=12,
            )
            # Fill two dense columns of 8.5pt body text to test readability under zoom.
            y = 78
            for line_no in range(1, 46):
                left = f"[{version_label}-P{idx:02d}-L{line_no:02d}] Inverted index posting list compression & BM25 scoring."
                right = f"[{version_label}-P{idx:02d}-R{line_no:02d}] Precision@10={0.80 + (idx % 10) * 0.01:.2f} Recall={0.91:.2f} alpha={line_no}"
                page.insert_text((48, y), left, fontsize=8.0)
                page.insert_text((310, y), right, fontsize=8.0)
                y += 16
        return document.tobytes()


class ReaderPreviewScaleTests(unittest.TestCase):
    def test_render_preview_default_compatibility_and_on_demand_scale(self):
        pdf = make_dense_pdf(2, "V1")
        default_png = render_preview(pdf, 1)
        scale_25_png = render_preview(pdf, 1, scale=2.5)
        scale_35_png = render_preview(pdf, 1, scale=3.5)
        scale_40_png = render_preview(pdf, 1, scale=4.0)

        w0, h0 = png_dimensions(default_png)
        w25, h25 = png_dimensions(scale_25_png)
        w35, h35 = png_dimensions(scale_35_png)
        w40, h40 = png_dimensions(scale_40_png)

        # Default (scale=None) stays at 1.5x A4 (~893x1263) for backward compatibility
        self.assertLessEqual(max(w0, h0), 1600)
        self.assertGreater(w25, w0)
        self.assertGreater(w35, w25)
        self.assertGreater(w40, w35)
        self.assertGreaterEqual(w40, 2300)

    def test_render_preview_caps_huge_page_edge_at_4096(self):
        with pymupdf.open() as document:
            page = document.new_page(width=2000, height=3000)
            page.insert_text((100, 120), "HUGE POSTER PAGE", fontsize=36)
            huge_pdf = document.tobytes()

        png = render_preview(huge_pdf, 1, scale=4.0)
        w, h = png_dimensions(png)
        self.assertLessEqual(max(w, h), 4096)
        self.assertGreaterEqual(max(w, h), 4000)

    def test_preview_http_endpoint_compat_scale_and_version_page_counts(self):
        with TemporaryDirectory(prefix="reader-preview-", ignore_cleanup_errors=True) as tmp:
            work = Path(tmp)
            folder = work / "papers"
            folder.mkdir()

            v1_pdf = make_dense_pdf(6, "V1")
            v2_pdf = make_dense_pdf(12, "V2")
            pdf_file = folder / "dense_reader_test.pdf"
            pdf_file.write_bytes(v1_pdf)

            db = Database(work / "library.sqlite3")
            db.initialize()
            bound = db.bind_folder(folder)

            env = os.environ | {
                "PAPER_SEARCH_DB": str(db.path),
                "PYTHONPATH": str(ROOT / "backend" / "src"),
                "PYTHONUTF8": "1",
            }
            with service(env, work / "uvicorn.log") as base:
                origin = base.removesuffix("/api/v1")

                # Import V1 (6 pages)
                res1 = expect_json(
                    base,
                    "/papers/import",
                    {"folder_id": bound["folder_id"], "relative_paths": ["dense_reader_test.pdf"]},
                )
                self.assertEqual(res1["imported"], 1)
                paper_id = res1["items"][0]["paper_id"]

                # Import V2 (12 pages)
                pdf_file.write_bytes(v2_pdf)
                res2 = expect_json(
                    base,
                    "/papers/import",
                    {"folder_id": bound["folder_id"], "relative_paths": ["dense_reader_test.pdf"]},
                )
                self.assertEqual(res2["versioned"], 1)

                # Legacy request (no scale param) returns exact default PNG
                code, media, legacy_png = request(origin, f"/api/v1/papers/{paper_id}/versions/2/preview?page=1")
                self.assertEqual((code, media), (200, "image/png"))
                self.assertEqual(legacy_png, render_preview(v2_pdf, 1))

                # On-demand higher scale returns sharper PNG
                code, media, hi_png = request(origin, f"/api/v1/papers/{paper_id}/versions/2/preview?page=1&scale=3.0")
                self.assertEqual((code, media), (200, "image/png"))
                self.assertEqual(hi_png, render_preview(v2_pdf, 1, scale=3.0))
                self.assertGreater(png_dimensions(hi_png)[0], png_dimensions(legacy_png)[0])

                # Invalid scale rejected with 422
                bad_low = expect_json(base, f"/papers/{paper_id}/versions/2/preview?page=1&scale=0.1", status=422)
                self.assertEqual(bad_low["error"]["code"], "invalid_parameters")
                bad_high = expect_json(base, f"/papers/{paper_id}/versions/2/preview?page=1&scale=9.0", status=422)
                self.assertEqual(bad_high["error"]["code"], "invalid_parameters")

                # Historical V1 has 6 pages, current V2 has 12 pages
                versions = expect_json(base, f"/papers/{paper_id}/versions")["items"]
                self.assertEqual([(v["version"], v["page_count"]) for v in versions], [(2, 12), (1, 6)])

                code_v1_p6, _, png_v1_p6 = request(origin, f"/api/v1/papers/{paper_id}/versions/1/preview?page=6&scale=2.5")
                self.assertEqual(code_v1_p6, 200)
                self.assertEqual(
                    expect_json(base, f"/papers/{paper_id}/versions/1/preview?page=7&scale=2.5", status=422)["error"]["code"],
                    "page_out_of_range",
                )

                code_v2_p12, _, png_v2_p12 = request(origin, f"/api/v1/papers/{paper_id}/versions/2/preview?page=12&scale=2.5")
                self.assertEqual(code_v2_p12, 200)
                self.assertNotEqual(png_v1_p6, png_v2_p12)
                self.assertEqual(
                    expect_json(base, f"/papers/{paper_id}/versions/2/preview?page=13&scale=2.5", status=422)["error"]["code"],
                    "page_out_of_range",
                )


if __name__ == "__main__":
    unittest.main()
