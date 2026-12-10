import logging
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
from paper_search.services.ooxml import read_docx, read_pptx
from paper_search.services.pdf_metadata import extract_metadata
from paper_search.services.structured import Metadata

LEGACY_OFFICE_EXTENSIONS = frozenset({".ppt", ".doc"})
OFFICE_TIMEOUT = 90
# MuPDF calls must not run concurrently in FastAPI worker threads.
_pdf_lock = Lock()
logger = logging.getLogger(__name__)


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
    pdf_metadata: Metadata | None = None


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


def optional_pdf_metadata(document: pymupdf.Document) -> Metadata | None:
    try:
        return extract_metadata(document)
    except (ValueError, RuntimeError, OverflowError) as error:
        logger.warning("PDF 元数据无法读取，继续处理正文（%s）", error)
        return None


def read_pdf_metadata(content: bytes) -> Metadata | None:
    """Read metadata alone when the matching PDF already has stored body text and previews."""
    try:
        with _pdf_lock, pymupdf.open(stream=content, filetype="pdf") as document:
            if document.page_count and not document.needs_pass:
                return optional_pdf_metadata(document)
    except (ValueError, RuntimeError) as error:
        logger.warning("已入库 PDF 的元数据无法读取（%s）", error)
    return None


def extract_pdf(content: bytes, kind: str, *, ocr: bool = False) -> Extracted:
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
            metadata = optional_pdf_metadata(document) if kind == "pdf_page" else None
            return Extracted(segments, document.page_count, pdf_metadata=metadata)
    except (RuntimeError, ValueError) as error:
        raise ImportFailure(f"PDF 解析失败（{error}）") from error


def find_soffice() -> str | None:
    configured = os.environ.get("PAPER_SEARCH_SOFFICE")
    if configured:
        if Path(configured).is_file():
            return configured
        raise ImportFailure(f"PAPER_SEARCH_SOFFICE 指向的文件不存在：{configured}")
    names = ("soffice.com", "soffice.exe", "soffice", "libreoffice") if os.name == "nt" else ("soffice", "libreoffice")
    for name in names:
        executable = shutil.which(name)
        if executable:
            return executable
    if os.name != "nt":
        return None
    # Windows default and per-user install locations.
    roots = [os.environ.get(name) for name in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)")]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        roots.append(Path(local) / "Programs")
    for root in roots:
        if not root:
            continue
        # Prefer the console launcher so subprocess.run blocks until conversion finishes.
        for name in ("soffice.com", "soffice.exe"):
            candidate = Path(root) / "LibreOffice" / "program" / name
            if candidate.is_file():
                return str(candidate)
    import winreg

    key = r"Software\Microsoft\Windows\CurrentVersion\App Paths\soffice.exe"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            candidate = Path(os.path.expandvars(winreg.QueryValue(hive, key)).strip('"'))
        except OSError:
            continue
        if candidate.is_file():
            return str(candidate)
    return None


def run_office(command: list[str]) -> int:
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags) as process:
        try:
            return process.wait(timeout=OFFICE_TIMEOUT)
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                # The Windows launcher may have started soffice.bin inside this private profile.
                try:
                    subprocess.run(
                        ["taskkill.exe", "/T", "/F", "/PID", str(process.pid)],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags, timeout=5,
                    )
                except (OSError, subprocess.TimeoutExpired):
                    logger.warning("无法结束 LibreOffice 转换的进程树（PID %d）", process.pid)
            process.kill()
            raise


def convert_office(content: bytes, extension: str) -> bytes:
    executable = find_soffice()
    if not executable:
        raise ImportFailure(f"{extension.upper().lstrip('.')} 转换需要 LibreOffice（soffice）")

    pdf_filter = 'pdf:impress_pdf_Export:{"ExportHiddenSlides":{"type":"boolean","value":"true"}}'
    if extension == ".doc":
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
            status = run_office([executable, f"-env:UserInstallation={profile.as_uri()}", "--headless",
                                 "--convert-to", pdf_filter, "--outdir", str(work), str(source)])
            preview = work / "original.pdf"
            if status or not preview.is_file():
                raise ImportFailure("LibreOffice 未生成预览，请检查文件是否损坏或需要密码")
            return preview.read_bytes()
        except subprocess.TimeoutExpired as error:
            raise ImportFailure(f"LibreOffice 转换超时（{OFFICE_TIMEOUT} 秒）") from error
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


def append_text_page(document, font, lines, width, height, *, font_size, line_height, margin):
    page = document.new_page(width=width, height=height)
    page.insert_font(fontname="preview", fontbuffer=font.buffer)
    for row, line in enumerate(lines, 1):
        if line.strip():
            page.insert_text((margin, margin + row * line_height), line,
                             fontname="preview", fontsize=font_size)
    return page.number + 1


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
                lines_on_page = lines[start:start + lines_per_page]
                number = append_text_page(document, font, lines_on_page, width, height,
                                          font_size=font_size, line_height=line_height, margin=margin)
                body = "\n".join(lines_on_page).strip()
                if body:
                    segments.append(Segment(body, number, "preview_page", number))
        document.subset_fonts()
        return Extracted(segments, document.page_count, document.tobytes(garbage=4, deflate=True))


def extract_slides(slides: list[str]) -> Extracted:
    font = pymupdf.Font("cjk")
    font_size, line_height, margin = 15, 22, 42
    height, width = pymupdf.paper_size("a4")
    segments = []
    with pymupdf.open() as document:
        for text in slides:
            lines = list(preview_lines(text, font, width - 2 * margin, font_size))
            page_height = max(height, 2 * margin + len(lines) * line_height)
            number = append_text_page(document, font, lines, width, page_height,
                                      font_size=font_size, line_height=line_height, margin=margin)
            if text:
                segments.append(Segment(text, number, "slide", number))
        document.subset_fonts()
        return Extracted(segments, document.page_count, document.tobytes(garbage=4, deflate=True))


def extract_file(content: bytes, extension: str, text: str | None) -> Extracted:
    if extension == ".pdf":
        with _pdf_lock:
            return extract_pdf(content, "pdf_page", ocr=True)
    if extension in LEGACY_OFFICE_EXTENSIONS:
        preview = convert_office(content, extension)
        kind = "slide" if extension == ".ppt" else "preview_page"
        with _pdf_lock:
            result = extract_pdf(preview, kind)
        return Extracted(result.segments, result.page_count, preview)
    try:
        if extension == ".pptx":
            slides = read_pptx(content)
            with _pdf_lock:
                return extract_slides(slides)
        if extension == ".docx":
            text = read_docx(content)
        if text is None:
            raise ImportFailure("缺少可解析的正文")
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
