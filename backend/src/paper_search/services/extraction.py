import logging
import os
import re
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
    page_warnings: tuple[str, ...] = ()


@lru_cache(maxsize=1)
def ocr_engine():
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as error:
        raise ImportFailure("缺少 OCR 依赖，请安装 backend/requirements-ocr.txt") from error
    return RapidOCR()


def reread_scan_line(text, crop, engine):
    """Accept a second reading only if it recovers exactly one omitted capital."""
    import numpy as np

    border = max(1, round(crop.shape[0] * 0.2))
    padded = np.pad(crop, ((border, border), (border, border), (0, 0)), constant_values=255)
    try:
        rows, _ = engine(padded)
    except Exception:
        logger.debug("OCR 单行复核失败，保留首次识别", exc_info=True)
        return text
    if not rows or len(rows) != 1:
        return text
    candidate = rows[0][1].strip()
    if len(candidate) != len(text) + 1:
        return text
    pos = next((i for i, (a, b) in enumerate(zip(text, candidate)) if a != b), len(text))
    if "A" <= candidate[pos] <= "Z" and candidate[pos + 1:] == text[pos:]:
        return candidate
    return text


def restore_scan_line(text, box, pixels, engine):
    """Recover spaces only when each capital on a horizontal OCR line maps to one ink run."""
    if not re.fullmatch(r"[A-Z]+(?: [A-Z]+)+", text) or not box:
        return text
    import numpy as np  # Provided by the optional RapidOCR dependency.

    xs, ys = zip(*box)
    left, top, right, bottom = pymupdf.Rect(min(xs), min(ys), max(xs), max(ys)).irect
    left, top = max(left, 0), max(top, 0)
    right, bottom = min(right, pixels.width), min(bottom, pixels.height)
    if right <= left or bottom <= top or abs(ys[1] - ys[0]) > (bottom - top) * 0.1:
        return text
    raster = np.frombuffer(pixels.samples_mv, dtype=np.uint8).reshape(pixels.height, pixels.width, pixels.n)
    crop = raster[top:bottom, left:right]
    ink = (crop[:, :, 0] < 140).any(axis=0)
    edges = np.flatnonzero(np.diff(ink, prepend=False, append=False))
    letters = text.replace(" ", "")
    if len(edges) == 2 * (len(letters) + 1):
        text = reread_scan_line(text, crop, engine)
        letters = text.replace(" ", "")
    if len(edges) != 2 * len(letters):
        return text
    gaps = edges[2::2] - edges[1:-1:2]
    # Calibrate against existing spaces, typical letter spacing and line height.
    known = np.cumsum([len(word) for word in text.split()[:-1]]) - 1
    threshold = max(0.8 * min(gaps[known]), 2.2 * np.median(gaps), 0.30 * (bottom - top))
    breaks = set(known) | set(np.flatnonzero(gaps >= threshold))
    return "".join(char + (" " if i in breaks else "") for i, char in enumerate(letters))


def ocr_page(page: pymupdf.Page) -> str:
    try:
        if os.environ.get("PAPER_SEARCH_OCR", "").strip().lower() == "off":
            raise ImportFailure("OCR 已关闭（PAPER_SEARCH_OCR=off）")
        engine = ocr_engine()
        scale = min(200 / 72, 3500 / max(page.rect.width, page.rect.height))
        pixels = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        result, _ = engine(pixels.tobytes("png"))
        if not result:
            raise ImportFailure("OCR 未识别到文字")
        text = "\n".join(restore_scan_line(row[1], row[0], pixels, engine) for row in result).strip()
        if not text:
            raise ImportFailure("OCR 未识别到文字")
        return text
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
            warnings = []
            for number, page in enumerate(document, 1):
                text = page.get_text(sort=True).strip()
                # A selectable page number alone does not make a scan searchable.
                folio_only = re.fullmatch(r"[-–—]?\s*\d{1,5}\s*[-–—]?", text)
                if ocr and (not text or folio_only) and page.get_image_info():
                    try:
                        text = ocr_page(page)
                    except ImportFailure as error:
                        warnings.append(str(error))
                        continue
                elif ocr and not text:
                    warnings.append(f"PDF 第 {number} 页：无可提取文字")
                if text:
                    segments.append(Segment(text, number, kind, number))
            if ocr and not segments:
                raise ImportFailure(f"整篇 PDF 未能提取正文。{warnings[0]}")
            metadata = optional_pdf_metadata(document) if kind == "pdf_page" else None
            return Extracted(segments, document.page_count, pdf_metadata=metadata, page_warnings=tuple(warnings))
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


DEFAULT_PREVIEW_SCALE = 1.5
DEFAULT_PREVIEW_MAX_EDGE = 1600
MIN_PREVIEW_SCALE = 0.5
MAX_PREVIEW_SCALE = 4.0
MAX_PREVIEW_EDGE = 4096


def render_preview(pdf: bytes, number: int, scale: float | None = None) -> bytes:
    try:
        with _pdf_lock, pymupdf.open(stream=pdf, filetype="pdf") as document:
            page = document[number - 1]
            longest_edge = max(page.rect.width, page.rect.height, 1.0)
            if scale is None:
                effective_scale = min(DEFAULT_PREVIEW_SCALE, DEFAULT_PREVIEW_MAX_EDGE / longest_edge)
            else:
                requested = max(MIN_PREVIEW_SCALE, min(float(scale), MAX_PREVIEW_SCALE))
                effective_scale = min(requested, MAX_PREVIEW_EDGE / longest_edge)
            return page.get_pixmap(matrix=pymupdf.Matrix(effective_scale, effective_scale), alpha=False).tobytes("png")
    except (RuntimeError, ValueError) as error:
        raise LibraryError("preview_unavailable", "无法渲染该版本的预览", 409) from error
