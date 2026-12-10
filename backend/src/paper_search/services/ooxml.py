"""Extract searchable text from modern Word and PowerPoint documents."""

from io import BytesIO
from zipfile import BadZipFile
from zlib import error as ZlibError

from docx import Document
from docx.opc.exceptions import OpcError as WordPackageError
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from lxml.etree import XMLSyntaxError
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.exc import PythonPptxError

from paper_search.errors import ImportFailure

OFFICE_PARSE_ERRORS = (
    WordPackageError, PythonPptxError, BadZipFile, XMLSyntaxError, ZlibError,
    OSError, EOFError, LookupError, ValueError, RuntimeError, AttributeError, TypeError,
)
WORD_TEXT = {qn("w:t"), qn("w:tab"), qn("w:br"), qn("w:cr")}


def word_paragraph(paragraph: Paragraph) -> str:
    pieces = []
    if paragraph.paragraph_format.page_break_before:
        pieces.append("\f")
    for node in paragraph._p.iter(*WORD_TEXT):
        if node.tag == qn("w:t"):
            pieces.append(node.text or "")
        elif node.tag == qn("w:tab"):
            pieces.append("\t")
        elif node.tag == qn("w:br") and node.get(qn("w:type")) == "page":
            pieces.append("\f")
        else:
            pieces.append("\n")
    return "".join(pieces)


def word_blocks(container):
    for block in container.iter_inner_content():
        if isinstance(block, Paragraph):
            yield word_paragraph(block)
        else:
            for row in block.rows:
                # Merged cells can appear more than once in the same row.
                cells = {cell._tc: cell for cell in row.cells}
                yield "\t".join("\n".join(word_blocks(cell)) for cell in cells.values())


def read_docx(content: bytes) -> str:
    try:
        return "\n".join(word_blocks(Document(BytesIO(content))))
    except OFFICE_PARSE_ERRORS as error:
        raise ImportFailure("无法读取 DOCX 文件结构，请确认文件格式正确、未损坏且未加密") from error


def slide_text(shapes):
    for shape in shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from slide_text(shape.shapes)
        elif shape.has_table:
            for row in shape.table.rows:
                yield "\t".join(cell.text for cell in row.cells if not cell.is_spanned)
        elif shape.has_text_frame:
            yield shape.text_frame.text.replace("\v", "\n")


def read_pptx(content: bytes) -> list[str]:
    try:
        slides = ["\n".join(slide_text(slide.shapes)).strip() for slide in Presentation(BytesIO(content)).slides]
    except OFFICE_PARSE_ERRORS as error:
        raise ImportFailure("无法读取 PPTX 文件结构，请确认文件格式正确、未损坏且未加密") from error
    if not slides:
        raise ImportFailure("PPTX 没有幻灯片")
    return slides
