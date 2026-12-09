import os
import shutil
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

import pymupdf

from paper_search.errors import ImportFailure, LibraryError

OFFICE_EXTENSIONS = frozenset({".ppt", ".pptx", ".doc", ".docx"})
SLIDE_EXTENSIONS = frozenset({".ppt", ".pptx"})
# MuPDF calls must not run concurrently in FastAPI worker threads.
_pdf_lock = Lock()


@dataclass(frozen=True)
class Segment:
    text: str
    page: int | None
    kind: str
    number: int


@dataclass(frozen=True)
class Extracted:
    segments: list[Segment]
    page_count: int = 0
    preview_pdf: bytes | None = None


@lru_cache(maxsize=1)
def ocr_engine():
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as error:
        raise ImportFailure("缺少 OCR 依赖，请安装 backend/requirements-ocr.txt") from error
    return RapidOCR()


def ocr_page(page: pymupdf.Page) -> str:
    try:
        engine = ocr_engine()
        scale = min(200 / 72, 3500 / max(page.rect.width, page.rect.height))
        pixels = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        result, _ = engine(pixels.tobytes("png"))
        if not result:
            raise ImportFailure("OCR 未识别到文字")
        return "\n".join(row[1] for row in result)
    except ImportFailure as error:
        raise ImportFailure(f"PDF 第 {page.number + 1} 页：{error}") from error
    except Exception as error:
        raise ImportFailure(f"PDF 第 {page.number + 1} 页 OCR 失败（{error}）") from error


def extract_pdf(content: bytes, kind: str, *, ocr: bool = False) -> tuple[list[Segment], int]:
    try:
        with pymupdf.open(stream=content, filetype="pdf") as document:
            if document.needs_pass:
                raise ImportFailure("PDF 需要密码，请先解密")
            if not document.page_count:
                raise ImportFailure("PDF 没有可读取的页面")
            segments = []
            for number, page in enumerate(document, 1):
                text = page.get_text(sort=True).strip()
                if ocr and not text and page.get_image_info():
                    text = ocr_page(page)
                if text:
                    segments.append(Segment(text, number, kind, number))
            return segments, document.page_count
    except (RuntimeError, ValueError) as error:
        raise ImportFailure(f"PDF 解析失败（{error}）") from error


def find_soffice() -> str | None:
    configured = os.environ.get("PAPER_SEARCH_SOFFICE")
    executable = configured or shutil.which("soffice") or shutil.which("libreoffice")
    if not executable and os.name == "nt":
        for variable in ("ProgramFiles", "ProgramFiles(x86)"):
            directory = os.environ.get(variable)
            if directory:
                candidate = Path(directory) / "LibreOffice" / "program" / "soffice.com"
                if candidate.is_file():
                    return str(candidate)
    return executable


def convert_office(content: bytes, extension: str) -> bytes:
    executable = find_soffice()
    if not executable:
        raise ImportFailure(f"{extension.upper().lstrip('.')} 转换需要 LibreOffice（soffice）")

    pdf_filter = 'pdf:impress_pdf_Export:{"ExportHiddenSlides":{"type":"boolean","value":"true"}}'
    if extension not in SLIDE_EXTENSIONS:
        pdf_filter = "pdf:writer_pdf_Export"

    with TemporaryDirectory(prefix="paper-search-office-", ignore_cleanup_errors=True) as temporary:
        work = Path(temporary)
        source = work / f"original{extension}"
        profile = work / "profile"
        (profile / "user").mkdir(parents=True)
        (profile / "user" / "registrymodifications.xcu").write_text(
            '<oor:items xmlns:oor="http://openoffice.org/2001/registry">'
            '<item oor:path="/org.openoffice.Office.Common/Security/Scripting">'
            '<prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop>'
            '</item></oor:items>', encoding="utf-8",
        )
        source.write_bytes(content)
        try:
            result = subprocess.run(
                [executable, f"-env:UserInstallation={profile.as_uri()}", "--headless",
                 "--convert-to", pdf_filter, "--outdir", str(work), str(source)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90, check=False,
            )
            preview = work / "original.pdf"
            if result.returncode or not preview.is_file():
                raise ImportFailure("LibreOffice 未生成预览，请检查文件是否损坏或需要密码")
            return preview.read_bytes()
        except subprocess.TimeoutExpired as error:
            raise ImportFailure("LibreOffice 转换超时（90 秒）") from error
        except OSError as error:
            raise ImportFailure(f"LibreOffice 无法运行或读取输出，请检查 PAPER_SEARCH_SOFFICE（{error}）") from error


def preview_lines(text: str, font: pymupdf.Font, width: float, font_size: int):
    for line in text.replace("\r\n", "\n").replace("\r", "\n").expandtabs(4).split("\n"):
        start = 0
        used = 0.0
        for offset, advance in enumerate(font.char_lengths(line, fontsize=font_size)):
            if used + advance > width and offset > start:
                # Wrap Latin words at spaces when possible, and CJK at the page edge.
                space = line.rfind(" ", start, offset)
                end = space + 1 if space >= start else offset
                yield line[start:end]
                start = end
                used = font.text_length(line[start:offset], fontsize=font_size)
            used += advance
        yield line[start:]


def extract_plain(text: str) -> Extracted:
    font = pymupdf.Font("cjk")
    font_size, line_height, margin = 11, 16, 48
    width, height = pymupdf.paper_size("a4")
    lines_per_page = (height - 2 * margin) // line_height
    segments = []
    with pymupdf.open() as document:
        for part in text.split("\f"):
            lines = list(preview_lines(part, font, width - 2 * margin, font_size))
            for start in range(0, len(lines), lines_per_page):
                page = document.new_page(width=width, height=height)
                page.insert_font(fontname="preview", fontbuffer=font.buffer)
                lines_on_page = lines[start:start + lines_per_page]
                for row, line in enumerate(lines_on_page, 1):
                    if line.strip():
                        page.insert_text((margin, margin + row * line_height), line,
                                         fontname="preview", fontsize=font_size)
                body = "\n".join(lines_on_page).strip()
                if body:
                    segments.append(Segment(body, page.number + 1, "preview_page", page.number + 1))
        document.subset_fonts()
        return Extracted(segments, document.page_count, document.tobytes(garbage=4, deflate=True))


def extract_file(content: bytes, extension: str, text: str | None) -> Extracted:
    if extension == ".pdf":
        with _pdf_lock:
            segments, page_count = extract_pdf(content, "pdf_page", ocr=True)
        return Extracted(segments, page_count)
    if extension in OFFICE_EXTENSIONS:
        preview = convert_office(content, extension)
        kind = "slide" if extension in SLIDE_EXTENSIONS else "preview_page"
        with _pdf_lock:
            segments, page_count = extract_pdf(preview, kind)
        return Extracted(segments, page_count, preview)
    if text is None:
        raise ImportFailure("缺少可解析的正文")
    try:
        with _pdf_lock:
            return extract_plain(text)
    except (RuntimeError, ValueError) as error:
        raise ImportFailure(f"文本预览生成失败（{error}）") from error


def render_preview(pdf: bytes, number: int) -> bytes:
    try:
        with _pdf_lock, pymupdf.open(stream=pdf, filetype="pdf") as document:
            page = document[number - 1]
            scale = min(1.5, 1600 / max(page.rect.width, page.rect.height))
            return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("png")
    except (RuntimeError, ValueError) as error:
        raise LibraryError("preview_unavailable", "无法渲染该版本的预览", 409) from error
