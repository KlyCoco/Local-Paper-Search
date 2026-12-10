"""Download unchanged arXiv PDFs with filenames derived from their Atom metadata."""

import re
import unicodedata
from dataclasses import dataclass
from html.parser import HTMLParser
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from paper_search.errors import LibraryError
from paper_search.services.rss import ARXIV_ID, children, field

MAX_METADATA_BYTES = 512 * 1024
MAX_PDF_BYTES = 64 * 1024 * 1024
MAX_FILENAME_BYTES = 180
HOSTS = {"arxiv.org", "www.arxiv.org", "export.arxiv.org"}
VERSION_SUFFIX = re.compile(r"v[0-9]+$")
INVALID_FILENAME = re.compile(r'[<>:"/\\|?*.\s_]+')
ATOM = "{http://www.w3.org/2005/Atom}"


@dataclass(frozen=True)
class ArxivMetadata:
    identifier: str
    title: str = ""
    authors: tuple[str, ...] = ()
    abstract: str = ""
    doi: str = ""
    submitted_at: str = ""

    @property
    def arxiv_doi(self) -> str:
        return f"10.48550/arXiv.{base_identifier(self.identifier)}"


def identifier_from_input(value: str) -> str | None:
    value = value.strip()
    if value.lower().startswith(("https://", "http://")):
        parts = urlsplit(value)
        if parts.hostname not in HOSTS or parts.username is not None:
            return None
        section, _, value = parts.path.lstrip("/").partition("/")
        if section not in {"abs", "pdf"}:
            return None
        value = value.removesuffix(".pdf")
    elif value.lower().startswith("arxiv:"):
        value = value[6:].strip()
    if "/" in value and not re.fullmatch(r"[a-z][a-z0-9]*(?:[.-][a-z0-9]+)*", value.partition("/")[0], re.I):
        return None
    return value.lower() if len(value) <= 64 and value.isascii() and ARXIV_ID.fullmatch(value) else None


def base_identifier(identifier: str) -> str:
    return VERSION_SUFFIX.sub("", identifier)


def pdf_filename(title: str, requested_id: str) -> str:
    suffix = requested_id.replace("/", "_") + ".pdf"
    title = unicodedata.normalize("NFKC", title)
    title = "".join(" " if unicodedata.category(char) == "Cc" else char
                    for char in title if unicodedata.category(char) not in {"Cf", "Cs"})
    stem = INVALID_FILENAME.sub("_", title).strip("_")
    budget = MAX_FILENAME_BYTES - len(suffix.encode("utf-8")) - 1
    stem = stem.encode("utf-8")[:budget].decode("utf-8", errors="ignore").rstrip("_")
    return f"{stem}_{suffix}" if stem else suffix


class ArxivRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parts = urlsplit(newurl)
        if parts.scheme != "https" or parts.hostname not in HOSTS or parts.username is not None:
            raise HTTPError(req.full_url, code, "Unexpected arXiv redirect", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _read_arxiv_response(url: str, accept: str, limit: int, timeout: int) -> tuple[bytes, str]:
    request = Request(url, headers={"User-Agent": "Local-Paper-Search/1.0", "Accept": accept})
    with build_opener(ArxivRedirects()).open(request, timeout=timeout) as response:
        data = response.read(limit + 1)
        final_url = response.geturl()
    if len(data) > limit:
        raise ValueError("arXiv response exceeds the size limit")
    return data, final_url


def read_arxiv(url: str, accept: str, limit: int, timeout: int) -> bytes:
    return _read_arxiv_response(url, accept, limit, timeout)[0]


class CitationFields(HTMLParser):
    def __init__(self):
        super().__init__()
        self.fields: dict[str, list[str]] = {}

    def handle_starttag(self, tag, attrs):
        properties = dict(attrs)
        name = properties.get("name") or ""
        if tag == "meta" and name.startswith("citation_") and (content := properties.get("content")):
            self.fields.setdefault(name, []).append(" ".join(content.split()))

    def first(self, field: str) -> str:
        return next(iter(self.fields.get(field, ())), "")


def citation_author_name(name: str) -> str:
    family, separator, rest = name.partition(",")
    if not separator or not rest.strip():
        return name
    given, suffix_separator, suffix = rest.strip().partition(",")
    return f"{given.strip()} {family.strip()}" + (f", {suffix.strip()}" if suffix_separator and suffix.strip() else "")


def fetch_arxiv_citation(identifier: str) -> ArxivMetadata:
    """Read the official citation fields of the exact arXiv abstract-page version."""
    identifier = identifier_from_input(identifier)
    if identifier is None:
        raise ValueError("Invalid arXiv identifier")
    url = "https://arxiv.org/abs/" + quote(identifier, safe="/")
    html, final_url = _read_arxiv_response(url, "text/html", MAX_METADATA_BYTES, 8)
    parser = CitationFields()
    parser.feed(html.decode("utf-8"))
    if (identifier_from_input(final_url) != identifier
            or parser.first("citation_arxiv_id").lower() != base_identifier(identifier)):
        return ArxivMetadata(identifier)
    return ArxivMetadata(identifier, parser.first("citation_title"),
                         tuple(citation_author_name(name) for name in parser.fields.get("citation_author", ())),
                         parser.first("citation_abstract"),
                         parser.first("citation_doi"), parser.first("citation_date").replace("/", "-"))


def fetch_arxiv_metadata(identifier: str) -> ArxivMetadata:
    query = urlencode({"id_list": identifier})
    xml = read_arxiv(f"https://export.arxiv.org/api/query?{query}", "application/atom+xml", MAX_METADATA_BYTES, 6)
    root = fromstring(xml, forbid_dtd=True)
    for entry in root.findall(f"{ATOM}entry"):
        resolved = identifier_from_input(field(entry, "id"))
        if not resolved or base_identifier(resolved) != base_identifier(identifier):
            continue
        if VERSION_SUFFIX.search(identifier) and resolved != identifier:
            continue
        return ArxivMetadata(
            resolved, " ".join(field(entry, "title").split()),
            tuple(name for author in children(entry, "author") if (name := field(author, "name"))),
            " ".join(field(entry, "summary").split()),
            field(entry, "doi"), field(entry, "published"),
        )
    return ArxivMetadata(identifier)


def download_arxiv_pdf(value: str) -> tuple[bytes, str, ArxivMetadata]:
    try:
        identifier = identifier_from_input(value)
    except ValueError:
        identifier = None
    if not identifier:
        raise LibraryError("invalid_arxiv_id", "请输入有效的 arXiv 编号或原文链接", 422)
    try:
        metadata = fetch_arxiv_metadata(identifier)
    except HTTPError as error:
        error.close()
        metadata = ArxivMetadata(identifier)
    except (OSError, HTTPException, ParseError, DefusedXmlException, ValueError, LookupError):
        metadata = ArxivMetadata(identifier)

    url = "https://arxiv.org/pdf/" + quote(metadata.identifier, safe="/")
    try:
        pdf = read_arxiv(url, "application/pdf", MAX_PDF_BYTES, 15)
    except HTTPError as error:
        error.close()
        if error.code == 404:
            raise LibraryError("arxiv_pdf_not_found", "arXiv 上没有找到该编号或版本的 PDF", 404) from error
        raise LibraryError("arxiv_download_failed", f"arXiv 下载失败（HTTP {error.code}）", 502) from error
    except (OSError, HTTPException, ValueError) as error:
        raise LibraryError("arxiv_download_failed", "无法下载 arXiv PDF，请检查网络、代理或文件大小", 502) from error
    if not pdf.startswith(b"%PDF-"):
        raise LibraryError("arxiv_download_failed", "arXiv 返回的内容不是 PDF 文件", 502)
    return pdf, pdf_filename(metadata.title, identifier), metadata
