"""Run the import contract against real files and two successive Uvicorn processes."""

import importlib.util
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener
from zipfile import ZipFile

import pymupdf

from paper_search.database import Database
from paper_search.services.extraction import find_soffice

ROOT = Path(__file__).resolve().parents[2]
HTTP = build_opener(ProxyHandler({}))
COMPOUND_FILE_MAGIC = bytes.fromhex("d0 cf 11 e0 a1 b1 1a e1")


def write_samples(samples: Path, office: str | None) -> None:
    from docx import Document
    from pptx import Presentation

    (samples / "正文.txt").write_text("第一页数据库\f第二页交接词", encoding="utf-8")
    (samples / "笔记.md").write_text("# 笔记\n\n" + "分页预览\n" * 50 + "Markdown尾页", encoding="utf-8")
    (samples / "子目录").mkdir()
    (samples / "子目录" / "正文.txt").write_text("同名独立文献", encoding="utf-8")
    (samples / "坏原件.pdf").write_bytes(b"invalid PDF")
    (samples.parent / "外部.txt").write_text("outside", encoding="utf-8")
    (samples / "条目.csv").write_text(
        'title,authors,year,keywords,abstract\n目录一,甲;乙,2025,索引;查询,"多行\n目录摘要一"\n'
        ',甲,,,缺了标题\n目录三,,,位置,目录摘要三\n', encoding="utf-8-sig",
    )
    (samples / "模板.txt").write_text(
        "title=模板一\nyear=2024\n\ntitle=\n\ntitle=模板三\nabstract=记录尾行",
        encoding="utf-8",
    )
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((55, 70), "FIRST ORIGINAL PAGE", fontsize=22)
        pdf.new_page()
        pdf.new_page().insert_text((55, 70), "THIRD ORIGINAL PAGE", fontsize=22)
        pdf.save(samples / "原页.pdf")
    with pymupdf.open() as scan, pymupdf.open() as pdf:
        scan.new_page().insert_text((60, 72), "SCANNED ARCHIVE RECORD", fontsize=27)
        pdf.new_page().insert_text((60, 72), "NATIVE TEXT PAGE", fontsize=22)
        page = pdf.new_page()
        page.insert_image(page.rect, pixmap=scan[0].get_pixmap(dpi=200))
        pdf.save(samples / "扫描.pdf")
    with pymupdf.open() as scan, pymupdf.open() as pdf:
        blank = scan.new_page().get_pixmap(dpi=72)
        page = pdf.new_page()
        page.insert_image(page.rect, pixmap=blank)
        pdf.save(samples / "无文字扫描.pdf")
    word = Document()
    word.add_paragraph("FIRST WORD PAGE")
    word.add_page_break()
    word.add_paragraph("SECOND WORD PAGE")
    word.save(samples / "分页.docx")
    (samples / "伪装文本.docx").write_text("Plain text disguised as Word.", encoding="utf-8")
    with ZipFile(samples / "损坏结构.docx", "w") as package:
        package.writestr("word/document.xml", "<document/>")
    slides = Presentation()
    for title in ("FIRST SLIDE", "SECOND SLIDE", "THIRD SLIDE"):
        slide = slides.slides.add_slide(slides.slide_layouts[5])
        slide.shapes.title.text = title
        if title == "SECOND SLIDE":
            slide._element.set("show", "0")
    slides.save(samples / "课件.pptx")
    if office:
        profile = f"-env:UserInstallation={(samples.parent / 'fixture-office-profile').as_uri()}"
        for modern, legacy in (("分页.docx", "doc:MS Word 97"), ("课件.pptx", "ppt:MS PowerPoint 97")):
            subprocess.run([office, profile, "--headless", "--convert-to", legacy, "--outdir",
                            str(samples), str(samples / modern)], check=True, timeout=90, capture_output=True)
            binary = samples / Path(modern).with_suffix("." + legacy.split(":")[0])
            assert binary.read_bytes().startswith(COMPOUND_FILE_MAGIC), binary


def request(base: str, route: str, payload=None, *, method=None, body=None, content_type="application/json", timeout=10):
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    query = Request(base + route, data=body, method=method, headers={"Content-Type": content_type} if body else {})
    try:
        response = HTTP.open(query, timeout=timeout)
    except HTTPError as error:
        response = error
    with response:
        data = response.read()
        media = response.headers.get_content_type()
        return response.code, media, json.loads(data) if media == "application/json" else data


@contextmanager
def service(environment: dict, log_path: Path):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    base = f"http://127.0.0.1:{port}/api/v1"
    args = [sys.executable, "-m", "uvicorn", "paper_search.main:app", "--host", "127.0.0.1", "--port", str(port)]
    with log_path.open("wb") as log:
        process = subprocess.Popen(args, cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(120):
                if process.poll() is not None:
                    raise RuntimeError("Uvicorn exited during startup")
                try:
                    if request(base, "/papers")[0] == 200:
                        break
                except URLError:
                    pass
                time.sleep(0.1)
            else:
                raise RuntimeError("Uvicorn did not start")
            yield base
        except Exception:
            print(log_path.read_text(encoding="utf-8", errors="replace"))
            raise
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)


def expect_json(base, route, payload=None, *, status=200, method=None, timeout=10):
    code, media, data = request(base, route, payload, method=method, timeout=timeout)
    assert (code, media) == (status, "application/json"), (route, code, data)
    return data


def assert_segment(base, paper_id, text, kind, number, *, version=1):
    detail = expect_json(base, f"/papers/{paper_id}")
    assert (detail["paper_id"], detail["version"]) == (paper_id, version), detail
    page = None if kind == "record" else number
    target = {"kind": kind, "number": number}
    assert any(text in segment["text"] and segment["location"] == target and segment["page"] == page
               for segment in detail["text_segments"]), detail
    return detail


def check_preview(base, paper_id, version, page):
    from PIL import Image

    code, media, data = request(base, f"/papers/{paper_id}/versions/{version}/preview?page={page}")
    assert (code, media) == (200, "image/png"), (code, data)
    with Image.open(io.BytesIO(data)) as image:
        image.verify()
    return data


def multipart(*files):
    boundary = "stage1-test-boundary"
    body = b"".join(
        f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="{name}"\r\n'
        'Content-Type: application/octet-stream\r\n\r\n'.encode() + content + b"\r\n"
        for name, content in files
    )
    return body + f"--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"


def run() -> None:
    with tempfile.TemporaryDirectory(prefix="stage1-", dir=ROOT / "data") as temporary:
        work = Path(temporary)
        samples = work / "资料"
        samples.mkdir()
        office = find_soffice()
        ocr = importlib.util.find_spec("rapidocr_onnxruntime") is not None
        write_samples(samples, office)
        db = work / "library.sqlite3"
        environment = os.environ | {"PAPER_SEARCH_DB": str(db), "PYTHONPATH": str(ROOT / "backend" / "src"),
                                    "PYTHONUTF8": "1"}
        bind = [sys.executable, "-m", "paper_search", "bind-folder", str(samples)]
        bound = json.loads(subprocess.check_output(bind, env=environment))
        assert bound == json.loads(subprocess.check_output(bind, env=environment)), bound
        folder_id = bound["folder_id"]
        office_names = ["分页.docx", "课件.pptx", "分页.doc", "课件.ppt"] if office else ["分页.docx", "课件.pptx"]
        invalid_docx_names = ["伪装文本.docx", "损坏结构.docx"]
        paths = ["正文.txt", "原页.pdf", "坏原件.pdf", "子目录/./正文.txt", "笔记.md", "条目.csv",
                 "模板.txt", "../外部.txt", "扫描.pdf", "无文字扫描.pdf", *office_names, *invalid_docx_names]
        with service(environment, work / "first.log") as base:
            assert expect_json(base, "/papers")["total"] == 0
            files = expect_json(base, f"/folders/{folder_id}/files")["items"]
            assert {entry["relative_path"] for entry in files} >= {"原页.pdf", "子目录/正文.txt"}
            result = expect_json(base, "/papers/import", {"folder_id": folder_id, "relative_paths": paths}, timeout=420)
            indexed = {(item["source_name"], item["row"]): item for item in result["items"] if item["paper_id"]}
            for item in result["items"]:
                print(item["source_name"], item["row"], item["status"], item["message"])
            expected = 8 + int(ocr) + (4 if office else 0)
            assert (result["imported"], result["failed"], result["versioned"], result["skipped"]) == (
                expected, 5 + int(not ocr) + (0 if office else 2) + len(invalid_docx_names), 0, 0,
            ), result
            for item in result["items"][-len(invalid_docx_names):]:
                assert item["status"] == "failed" and item["paper_id"] is None and item["version"] is None, item
                assert "无法读取 DOCX 文件结构" in item["message"], item
            assert expect_json(base, "/papers")["total"] == expected
            txt, pdf = (result["items"][position]["paper_id"] for position in (0, 1))
            assert txt != result["items"][3]["paper_id"], result
            assert_segment(base, txt, "第二页交接词", "preview_page", 2)
            assert_segment(base, pdf, "THIRD ORIGINAL PAGE", "pdf_page", 3)
            assert_segment(base, indexed["笔记.md", None]["paper_id"], "Markdown尾页", "preview_page", 2)
            row = indexed["条目.csv", 3]["paper_id"]
            detail = assert_segment(base, row, "目录摘要三", "record", 3)
            assert detail["file_url"] is None and detail["year"] is None and detail["authors"] == []
            assert expect_json(base, f"/papers/{row}/file", status=404)["error"]["code"] == "file_not_found"
            assert_segment(base, indexed["模板.txt", 3]["paper_id"], "记录尾行", "record", 3)
            first_row = expect_json(base, f"/papers/{indexed['条目.csv', 1]['paper_id']}")
            assert (first_row["authors"], first_row["year"], first_row["keywords"]) == (["甲", "乙"], 2025, ["索引", "查询"])
            if ocr:
                scan = indexed["扫描.pdf", None]["paper_id"]
                assert_segment(base, scan, "SCANNED", "pdf_page", 2)
                check_preview(base, scan, 1, 2)
                assert any("OCR 未识别到文字" in item["message"] for item in result["items"]), result
            else:
                assert any("缺少 OCR 依赖" in item["message"] for item in result["items"]), result
            if office:
                for name in office_names:
                    paper = indexed[name, None]["paper_id"]
                    if name.startswith("分页"):
                        assert_segment(base, paper, "SECOND WORD PAGE", "preview_page", 2)
                    else:
                        assert_segment(base, paper, "SECOND SLIDE", "slide", 2)
                        assert_segment(base, paper, "THIRD SLIDE", "slide", 3)
                    check_preview(base, paper, 1, 2)
                word_id = indexed["分页.docx", None]["paper_id"]
                word_path = samples / "分页.docx"
                word_v1 = word_path.read_bytes()
                word_path.write_bytes((samples / "伪装文本.docx").read_bytes())
                replacement = expect_json(base, "/papers/import", {"folder_id": folder_id, "relative_paths": [word_path.name]})
                assert replacement["failed"] == 1 and replacement["items"][0]["paper_id"] is None, replacement
                assert_segment(base, word_id, "SECOND WORD PAGE", "preview_page", 2)
                assert request(base, f"/papers/{word_id}/file")[2] == word_v1
            else:
                assert sum("需要 LibreOffice" in item["message"] for item in result["items"]) == 2, result
            old_preview = check_preview(base, txt, 1, 2)
            assert check_preview(base, pdf, 1, 2) != check_preview(base, pdf, 1, 3)
            assert expect_json(base, f"/papers/{pdf}/versions/1/preview?page=4", status=422)["error"]["code"] == "page_out_of_range"
            old_txt = (samples / "正文.txt").read_bytes()
            old_pdf = (samples / "原页.pdf").read_bytes()
            (samples / "正文.txt").write_text("正文 V2\f新版交接词", encoding="utf-8")
            (samples / "原页.pdf").write_bytes(b"corrupt replacement")
            again = expect_json(base, "/papers/import", {"folder_id": folder_id,
                                "relative_paths": ["./正文.txt", "正文.txt", "原页.pdf", "条目.csv"]})
            assert (again["versioned"], again["skipped"], again["failed"]) == (1, 3, 2), again
            assert again["items"][0]["paper_id"] == txt and again["items"][0]["version"] == 2
            assert_segment(base, txt, "新版交接词", "preview_page", 2, version=2)
            assert_segment(base, pdf, "THIRD ORIGINAL PAGE", "pdf_page", 3)
            assert request(base, f"/papers/{pdf}/file")[2] == old_pdf
            assert request(base, f"/papers/{txt}/versions/1/file")[2] == old_txt
            assert check_preview(base, txt, 1, 2) == old_preview
            assert check_preview(base, txt, 2, 2) != old_preview
            history = expect_json(base, f"/papers/{txt}/versions")["items"]
            assert [(item["version"], item["is_current"]) for item in history] == [(2, True), (1, False)], history
            body, content_type = multipart(("rows.csv", (samples / "条目.csv").read_bytes()),
                                           ("new.txt", b"title=new record\nabstract=multipart text"),
                                           ("plain.txt", b"ordinary text"), ("attachment.pdf", old_pdf))
            code, _, uploaded = request(base, "/papers/import", body=body, content_type=content_type)
            assert code == 200 and (uploaded["imported"], uploaded["skipped"], uploaded["failed"]) == (1, 2, 3), uploaded
            posted = uploaded["items"][3]["paper_id"]
            assert assert_segment(base, posted, "multipart text", "record", 1)["source_path"] is None
            listing = expect_json(base, "/papers?page=2&page_size=2")
            assert listing["total"] == expected + 1 and len(listing["items"]) == 2
            assert "text_segments" not in listing["items"][0]
            assert expect_json(base, "/papers?page_size=101", status=422)["error"]["code"] == "invalid_parameters"
            assert expect_json(base, "/papers/999999", status=404)["error"]["code"] == "paper_not_found"
            assert expect_json(base, f"/papers/{txt}/versions/3/file", status=404)["error"]["code"] == "version_not_found"
            expected_list = expect_json(base, "/papers")
            expected_detail = expect_json(base, f"/papers/{txt}")

        # Remove the source directory from its bound path before reopening the database.
        samples.rename(work / "moved")
        with service(environment, work / "second.log") as base:
            assert expect_json(base, "/papers") == expected_list
            assert expect_json(base, f"/papers/{txt}") == expected_detail
            assert request(base, f"/papers/{txt}/versions/1/file")[2] == old_txt
            assert check_preview(base, txt, 1, 2) == old_preview
            assert expect_json(base, f"/folders/{folder_id}/files", status=503)["error"]["code"] == "folder_unavailable"
        stored = Database(db).text_handoff(txt, 1)
        assert stored["version"] == 1 and "第二页交接词" in stored["text_segments"][1]["text"], stored
        print(f"Restart verified: {expected_list['total']} records, V1/V2 snapshots, previews and text segments")


if __name__ == "__main__":
    run()
