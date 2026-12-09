import re
import unicodedata
from dataclasses import dataclass
from statistics import median
from xml.etree.ElementTree import Element, ParseError

import pymupdf
from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from paper_search.services.structured import Metadata


DC = "{http://purl.org/dc/elements/1.1/}"
RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
PRISM = "{http://prismstandard.org/namespaces/basic/"
ABSTRACT = re.compile(r"^abstract\b(?:\s*[:.\u2013\u2014-]\s*|$)(.*)$", re.I)
KEYWORDS = re.compile(r"^(?:key\s*words?|index terms?)\b(?:\s*[:.\u2013\u2014-]\s*|$)(.*)$", re.I)
SECTION_LABEL = re.compile(r"(?:abstract|key\s*words?|index terms?)", re.I)
SECTION = re.compile(
    r"^(?:(?:\d+(?:\.\d+)*\.?|[IVX]+\.)\s+)?(?:introduction|background|methods?|results?|discussion|"
    r"conclusions?|related work|references|acknowledg(?:e)?ments|article (?:info|history)|highlights)\b"
    r"(?:\s*[.:\u2013\u2014-]|$)", re.I,
)
PUBLISHED = re.compile(
    r"^(?:first published|published(?:\s+(?:online|on|in print))?|publication (?:date|year))\b"
    r"\s*[:.\u2013\u2014-]?\s*(?=\d|[A-Z]{3,9}\s+\d)(.{4,42})$", re.I,
)
YEAR = re.compile(r"(?<!\d)(?:18|19|20|21)\d{2}(?!\d)")
PLACEHOLDER = re.compile(
    r"^(?:untitled(?: document)?|title|abstract|unknown(?: author)?|anonymous|user|admin|author|"
    r"microsoft (?:office|word).*|adobe acrobat.*|document\d*|default|none|n/a)$", re.I,
)
FRONT_MATTER = re.compile(
    r"^(?:https?://|doi\s*[:.]|10\.\d{4,}/|issn\b|isbn\b|arxiv\b|©|\(cid:|"
    r"received\b|accepted\b|published\b|copyright\b|volume\b|vol\.\s|open access\b|"
    r"(?:research |review |original )?article\s*$|journal of\b|proceedings of\b)", re.I,
)
AFFILIATION = re.compile(
    r"\b(?:university|universit[eé]|institute|department|laboratory|laboratories|hospital|"
    r"school of|college of|faculty of|research center|research centre|et al)\b|@", re.I,
)
NAME_WORD = re.compile(r"[^\W\d_]+(?:[.’'\-][^\W\d_]+)*\.?$", re.UNICODE)
CONFERENCE = re.compile(
    r"^(?:published as an? (?:conference|journal) paper (?:at|in)\b|"
    r"\d+(?:st|nd|rd|th)\s+.{0,48}\bconference\b)", re.I,
)


@dataclass(frozen=True)
class Line:
    text: str
    x: float
    y: float
    right: float
    bottom: float
    size: float


def clean(value: str) -> str:
    return " ".join(value.replace("\u00ad", "").split()).strip()


def usable_title(value: str) -> str:
    value = clean(value)
    if not (3 <= len(value) <= 300 and any(character.isalpha() for character in value)):
        return ""
    if (PLACEHOLDER.match(value) or FRONT_MATTER.match(value) or ABSTRACT.match(value)
            or KEYWORDS.match(value) or SECTION.match(value) or re.search(r"\.(?:pdf|docx?|tex)$", value, re.I)
            or "\ufffd" in value):
        return ""
    return value


def distinct(values) -> tuple[str, ...]:
    result = {}
    for value in values:
        if value := clean(value).strip(" ,;•"):
            result.setdefault(value.casefold(), value)
    return tuple(result.values())


def keyword_list(values) -> tuple[str, ...]:
    terms = distinct(value.strip().rstrip(".") for value in values)
    if len(terms) > 25 or any(len(term) > 100 or len(term.split()) > 10 for term in terms):
        return ()
    return tuple(term for term in terms if any(char.isalpha() for char in term) and not PLACEHOLDER.match(term))


def author_list(value: str, *, explicit: bool = False) -> tuple[str, ...]:
    names = distinct(re.split(r"\s*(?:;|\||,?\s+(?:and|&)\s+)\s*", value, flags=re.I))
    if len(names) == 1 and "," in names[0]:
        parts = distinct(names[0].split(","))
        # The Author property often stores a single person as "Surname, Given name".
        if not (explicit and len(parts) == 2 and all(len(part.split()) == 1 for part in parts)):
            names = parts
    names = distinct(re.sub(r"[\d*†‡]+$", "", name).strip() for name in names)
    if not names or len(names) > 30 or any(PLACEHOLDER.match(name) or AFFILIATION.search(name) for name in names):
        return ()
    if explicit and all(len(name) <= 100 and not re.search(r"[\d/@]", name) for name in names):
        return names
    return names if all(
        2 <= len(words := name.split()) <= 5
        and all(NAME_WORD.fullmatch(word) and (word[0].isupper() or word in {"de", "del", "van", "von", "da", "di"})
                for word in words)
        for name in names
    ) else ()


def page_lines(page: pymupdf.Page) -> list[Line]:
    flags = pymupdf.TEXTFLAGS_DICT & ~(pymupdf.TEXT_PRESERVE_IMAGES | pymupdf.TEXT_PRESERVE_LIGATURES)
    lines = []
    for block in page.get_text("dict", flags=flags)["blocks"]:
        for line in block.get("lines", ()):
            if line["dir"][0] < 0.98:
                continue
            spans = [span for span in line["spans"] if not span["flags"] & pymupdf.TEXT_FONT_SUPERSCRIPT]
            if not spans:
                continue
            lead = spans[0]["text"]
            rest = "".join(span["text"] for span in spans[1:])
            if SECTION_LABEL.fullmatch(clean(lead)) and rest and rest.lstrip()[:1].isalnum():
                lead = lead.rstrip() + ": "
            value = clean(lead + rest).strip("\ufeff")
            if value:
                lines.append(Line(value, *line["bbox"], max(span["size"] for span in spans)))
    return lines


def follows(previous: Line, line: Line) -> bool:
    return (0 < line.y - previous.y <= 2.2 * previous.size
            and line.x < previous.right and line.right > previous.x
            and abs(line.size - previous.size) <= max(1, previous.size * 0.2))


def section_text(lines: list[Line], marker: re.Pattern, limit: int) -> str:
    for index, header in enumerate(lines):
        match = marker.match(header.text)
        if not match:
            continue
        parts = [match[1]] if match[1] else []
        previous = header
        for line in lines[index + 1:index + limit + 1]:
            if (ABSTRACT.match(line.text) or KEYWORDS.match(line.text) or SECTION.match(line.text)
                    or FRONT_MATTER.match(line.text) or PUBLISHED.match(line.text)):
                break
            # A heading can be larger or narrower than its body. Once reading the body,
            # stop at column jumps and large gaps instead of absorbing neighboring text.
            if not follows(previous, line):
                starts_body = (previous is header and not parts and 0 < line.y - header.y <= 3 * header.size
                               and line.x < header.right and line.right > header.x)
                if not starts_body:
                    break
            parts.append(line.text)
            previous = line
        if parts:
            return clean(" ".join(parts))
    return ""


def page_title(lines: list[Line], height: float) -> tuple[str, float]:
    reading_order = sorted(lines, key=lambda line: (line.y, line.x))
    top = next((line.y for line in reading_order if ABSTRACT.match(line.text) or KEYWORDS.match(line.text)), height * 0.43)
    candidates = [line for line in reading_order if line.y < min(top, height * 0.5)]
    typical = median(line.size for line in lines) if lines else 0
    for line in candidates:
        if match := re.match(r"^title\s*:\s*(.+)$", line.text, re.I):
            if title := usable_title(match[1]):
                return title, line.bottom
    prominent = [line for line in candidates if line.size >= max(14, typical * 1.2, typical + 2)
                 and usable_title(line.text)]
    if not prominent:
        return "", 0
    largest = max(prominent, key=lambda line: line.size)
    start = prominent.index(largest)
    while start and follows(prominent[start - 1], prominent[start]):
        start -= 1
    group = [prominent[start]]
    for line in prominent[start + 1:]:
        if not follows(group[-1], line):
            break
        group.append(line)
    title = usable_title(" ".join(line.text for line in group))
    return (title, group[-1].bottom) if len(title.split()) >= 2 else ("", 0)


def page_authors(lines: list[Line], title_end: float) -> tuple[str, ...]:
    for line in lines:
        if match := re.match(r"^authors?\s*:\s*(.+)$", line.text, re.I):
            if names := author_list(match[1], explicit=True):
                return names
    if not title_end:
        return ()
    abstract_y = min((line.y for line in lines if ABSTRACT.match(line.text)), default=title_end + 90)
    front = [line for line in lines if title_end - 1 <= line.y < abstract_y]
    if not front:
        return ()
    ordered = sorted(front, key=lambda line: (line.y, line.x))
    first = ordered[0]
    if first.y > title_end + 90 or FRONT_MATTER.match(first.text):
        return ()
    row = sorted((line for line in ordered if abs(line.y - first.y) <= 2), key=lambda line: line.x)
    names = [name for line in row for name in author_list(line.text)]
    if not names:
        return ()
    if len(row) == 1:
        previous = first
        for line in ordered[1:]:
            if not previous.text.endswith(",") or not follows(previous, line) or not (more := author_list(line.text)):
                break
            names.extend(more)
            previous = line
    else:
        # Some papers place each author in a cell above their email address.
        # For later rows require a contact matching a name and the same column.
        for index, line in enumerate(front):
            if line.y <= first.y + 2 or not (more := author_list(line.text)):
                continue
            for contact in front[index + 1:index + 3]:
                email = re.search(r"\b([\w.+-]+)@[\w.-]+\.[a-z]{2,}\b", contact.text, re.I)
                if email and 0 < contact.y - line.y <= 45 and contact.x < line.right and contact.right > line.x:
                    names.extend(name for name in more if email_matches(name, email[1]))
                    break
    return distinct(names)


def email_matches(name: str, address: str) -> bool:
    def ascii_name(value: str) -> str:
        return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", value.casefold()))

    address = ascii_name(address)
    return any(len(part) >= 3 and part in address for word in name.split() if (part := ascii_name(word)))


def xmp_root(document: pymupdf.Document) -> Element:
    try:
        return fromstring(document.get_xml_metadata())
    except (ParseError, DefusedXmlException, UnicodeError, LookupError, ValueError, RuntimeError):
        return Element("empty")


def xmp_values(root: Element, term: str) -> tuple[str, ...]:
    for node in root.iter(f"{DC}{term}"):
        values = node.findall(f".//{RDF}li")
        if term in {"title", "description"} and values:
            values = sorted(values, key=lambda item: not item.get(XML_LANG, "").startswith(("x-default", "en")))
        if result := distinct("".join(value.itertext()) for value in values or [node]):
            return result
    return distinct(node.attrib.get(f"{DC}{term}", "") for node in root.iter())


def publication_year(xmp: Element, lines: list[Line]) -> int | None:
    def publication_date(tag: str) -> bool:
        return tag.startswith(PRISM) and tag.partition("}")[2] in {"publicationDate", "coverDate"}

    values = []
    for node in xmp.iter():
        if publication_date(node.tag):
            values.append(node.text or "")
        values.extend(value for tag, value in node.attrib.items() if publication_date(tag))
    years = set(YEAR.findall(" ".join(values)))
    if len(years) == 1:
        return int(years.pop())
    dated = (line.text for line in lines if PUBLISHED.match(line.text) or CONFERENCE.match(line.text))
    years = set(YEAR.findall(" ".join(dated)))
    return int(years.pop()) if len(years) == 1 else None


def extract_metadata(document: pymupdf.Document) -> Metadata:
    info = document.metadata or {}
    xmp = xmp_root(document)
    first = document[0]
    lines = page_lines(first)
    header, title_end = page_title(lines, first.rect.height)
    title_options = (*xmp_values(xmp, "title"), info.get("title") or "", header)
    title = next((title for option in title_options if (title := usable_title(option))), "")
    authors = distinct(name for item in xmp_values(xmp, "creator") for name in author_list(item, explicit=True))
    authors = authors or author_list(info.get("author") or "", explicit=True) or page_authors(lines, title_end)
    on_page = keyword_list(re.split(r"[,;•·|]", section_text(lines, KEYWORDS, 3)))
    subjects = keyword_list(xmp_values(xmp, "subject"))
    keywords = on_page or subjects or keyword_list(re.split(r"[,;•|]", info.get("keywords") or ""))
    abstract = section_text(lines, ABSTRACT, 30)
    if len(abstract.split()) < 8:
        subject = ABSTRACT.match(clean(info.get("subject") or ""))
        options = ((subject[1] if subject else ""), *xmp_values(xmp, "description"))
        abstract = next((value for value in options if len(value.split()) >= 12 and re.search(r"[.!?]$", value)), "")
    return Metadata(title, authors, publication_year(xmp, lines), keywords, abstract)
