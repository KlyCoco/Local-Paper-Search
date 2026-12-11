import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from statistics import median
from xml.etree.ElementTree import Element, ParseError

import pymupdf
from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from paper_search.services.structured import Metadata
from paper_search.services.metadata_keywords import generate_keywords
from paper_search.services.terms import keyword_labels


DC = "{http://purl.org/dc/elements/1.1/}"
RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
PRISM = "{http://prismstandard.org/namespaces/basic/"
DCTERMS = "{http://purl.org/dc/terms/}"
ARXIV_STAMP = re.compile(
    r"(?im)^\s*arxiv:((?:[0-9]{4}\.[0-9]{4,5}|[a-z][a-z.\-]+/[0-9]{7})(?:v[0-9]+)?)"
    r"[ \t]*(?:\[[^\]\r\n]+\])?[ \t]*(?:(\d{1,2}[ \t]+[a-z]{3}[ \t]+\d{4})[ \t]*)?$",
)
DOI = re.compile(r"10\.\d{4,9}/[-._;()/:a-z0-9]+", re.I)
DOI_LABEL = re.compile(r"^\s*(?:doi\s*[:：]\s*|https?://(?:dx\.)?doi\.org/)", re.I)
ABSTRACT = re.compile(r"^(?:abstract\b|摘\s*要)(?:\s*[:：.\u2013\u2014-]\s*|$)(.*)$", re.I)
KEYWORDS = re.compile(r"^(?:(?:key\s*words?|index terms?)\b|关\s*键\s*词)(?:\s*[:：.\u2013\u2014-]\s*|$)(.*)$", re.I)
SECTION_LABEL = re.compile(r"(?:abstract|key\s*words?|index terms?|摘\s*要|关\s*键\s*词)", re.I)
SECTION = re.compile(
    r"^(?:(?:\d+(?:\.\d+)*\.?|[IVX]+\.)\s+)?(?:introduction|background|methods?|results?|discussion|"
    r"conclusions?|related work|references|acknowledg(?:e)?ments|article (?:info|history)|highlights)\b"
    r"(?:\s*[.:\u2013\u2014-]|$)", re.I,
)
PUBLISHED = re.compile(
    r"^(?:first published|published(?:\s+(?:online|on|in print))?|publication (?:date|year))\b"
    r"\s*[:.\u2013\u2014-]?\s*(?=\d|[A-Z]{3,9}\s+\d)(.{4,42})$", re.I,
)
CN_PUBLISHED = re.compile(r"^(?:(?:出版|发表|刊发)(?:日期|时间|年份)?\s*[:：]\s*(?:18|19|20|21)\d{2}|"
                          r"(?:18|19|20|21)\d{2}\s*年\s*第\s*\d+\s*(?:期|卷))")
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
    r"school of|college of|faculty of|research center|research centre|research team|corporation|"
    r"google(?: ai| research)|openai|genai|meta ai|microsoft research|brain team|et al)\b|@", re.I,
)
NAME_WORD = re.compile(r"[^\W\d_]+(?:[.’'\-][^\W\d_]+)*\.?$", re.UNICODE)
CONFERENCE = re.compile(
    r"^(?:published as an? (?:conference|journal) paper (?:at|in)\b|"
    r"\d+(?:st|nd|rd|th)\s+.{0,48}\bconference\b)", re.I,
)
HAN = r"\u3400-\u9fff"
HAN_SPACE = re.compile(rf"(?<=[{HAN}])\s+(?=[{HAN}])")
BYLINE_MARK = re.compile(r"^[■●▪◆◇★☆*＊•]+\s*")
CN_AFFILIATION = re.compile(r"大学|学院|学校|中学|研究[院所室中心]|实验室|编辑部|出版社|委员会|杂志|学报|期刊|教研|集团|公司|医院|协会")
CN_NAME = re.compile(rf"[{HAN}]{{2,4}}(?:[·・][{HAN}]{{1,8}})*$")
CN_SECTION = re.compile(r"^(?:[一二三四五六七八九十]+[、．.]|\d+(?:\.\d+)*[、．.\s]|引言|参考文献|中图分类号|文献标识码|文章编号|基金项目|作者简介)")


@dataclass(frozen=True)
class Line:
    text: str
    x: float
    y: float
    right: float
    bottom: float
    size: float
    author_text: str = ""
    baseline: float = 0


def clean(value: str) -> str:
    return " ".join(value.replace("\u00ad", "").split()).strip()


def usable_title(value: str) -> str:
    value = HAN_SPACE.sub("", clean(value))
    if not (3 <= len(value) <= 300 and any(character.isalpha() for character in value)):
        return ""
    if (missing_metadata(value) or FRONT_MATTER.match(value) or ABSTRACT.match(value)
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
    terms = tuple(keyword_labels(clean(value).strip(" ,;•").rstrip(".") for value in values).values())
    if len(terms) > 25 or any(len(term) > 100 or len(term.split()) > 10 or bad_text(term) for term in terms):
        return ()
    return tuple(term for term in terms if any(char.isalpha() for char in term) and not missing_metadata(term))


def bad_text(text: str) -> bool:
    return "\ufffd" in text or "(cid:" in text


def author_list(value: str, *, explicit: bool = False) -> tuple[str, ...]:
    value = BYLINE_MARK.sub("", value.strip())
    if re.search(rf"[{HAN}]", value):
        chunks = re.split(r"[,，;；、|]", value)
        names = []
        for chunk in chunks:
            parts = re.split(r"\s{2,}", chunk.strip())
            for part in parts:
                name = HAN_SPACE.sub("", re.sub(r"[0-9¹²³*＊†‡]+$", "", part.strip()).strip())
                if not CN_NAME.fullmatch(name) or CN_AFFILIATION.search(name) or missing_metadata(name):
                    return ()
                names.append(name)
        return distinct(names)
    names = distinct(re.split(r"\s*(?:;|\||,?\s+(?:and|&)\s+)\s*", value, flags=re.I))
    if len(names) == 1 and "," in names[0]:
        parts = distinct(names[0].split(","))
        # The Author property often stores a single person as "Surname, Given name".
        if not (explicit and len(parts) == 2 and all(len(part.split()) == 1 for part in parts)):
            names = parts
    names = distinct(re.sub(r"[\d*†‡]+$", "", name).strip() for name in names)
    if not names or any(PLACEHOLDER.match(name) or AFFILIATION.search(name) for name in names):
        return ()
    if explicit and all(len(name) <= 100 and not re.search(r"[\d/@]", name) for name in names):
        return names
    return names if all(
        2 <= len(words := name.split()) <= 5
        and all(NAME_WORD.fullmatch(word) and (word[0].isupper() or word in {"de", "del", "van", "von", "da", "di"})
                for word in words)
        for name in names
    ) else ()


def missing_metadata(value) -> bool:
    if isinstance(value, (list, tuple)):
        return all(missing_metadata(item) for item in value)
    if isinstance(value, str):
        value = clean(value).casefold()
        return not value or bool(PLACEHOLDER.fullmatch(value)) or value in {
            "作者未知", "未知作者", "作者未填写", "未填写", "未知", "年份未知", "null",
        }
    return value is None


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
                size = max(span["size"] for span in spans)
                # TeX often separates author names with a wide whitespace span.
                separate = []
                for index, span in enumerate(spans):
                    text = span["text"]
                    width = span["bbox"][2] - span["bbox"][0]
                    neighbors_are_names = (text.isspace() and 0 < index < len(spans) - 1 and width >= size * 0.32
                                           and author_list(spans[index - 1]["text"]) and author_list(spans[index + 1]["text"]))
                    separate.append(";" if text.isspace() and (width >= size * 0.46 or neighbors_are_names) else text)
                author_text = "".join(separate)
                lines.append(Line(value, *line["bbox"], size, author_text, spans[-1]["origin"][1]))
    # Chinese typesetting can store the heading or each glyph of a tracked name as separate lines.
    # Join only neighboring fragments with the same baseline, avoiding same-height newspaper columns.
    reading = sorted(lines, key=lambda line: (line.baseline, line.x))
    merged = {}
    consumed = set()
    for index, first in enumerate(reading[:-1]):
        if first in consumed:
            continue
        lead = BYLINE_MARK.sub("", first.text)
        heading = re.fullmatch(r"摘|关(?:\s*键)?", lead)
        byline = BYLINE_MARK.match(first.text) and re.fullmatch(rf"[{HAN}]?", lead)
        if not (heading or byline):
            continue
        chain = [first]
        for next_line in reading[index + 1:index + 3]:
            if abs(first.baseline - next_line.baseline) > 1 or not (
                0 <= next_line.x - chain[-1].right <= first.size * 1.35
            ):
                break
            chain.append(next_line)
            combined = "".join(line.text for line in chain)
            if (heading and (ABSTRACT.match(combined) or KEYWORDS.match(combined))) or (
                byline and author_list(combined)
            ):
                merged[first] = Line(combined, first.x, min(line.y for line in chain),
                                     next_line.right, max(line.bottom for line in chain),
                                     first.size, combined, first.baseline)
                consumed.update(chain[1:])
                break
    return [merged.get(line, line) for line in lines if line not in consumed]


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
            if (ABSTRACT.match(line.text) or KEYWORDS.match(line.text) or SECTION.match(line.text) or CN_SECTION.match(line.text)
                    or FRONT_MATTER.match(line.text) or PUBLISHED.match(line.text) or CN_PUBLISHED.match(line.text)):
                break
            # A heading can be larger or narrower than its body. Once reading the body,
            # stop at column jumps and large gaps instead of absorbing neighboring text.
            if not follows(previous, line):
                starts_body = (previous is header and not parts and 0 < line.y - header.y <= 3 * header.size
                               and line.x < header.right and line.right > header.x)
                if not starts_body:
                    break
            if marker is KEYWORDS:
                chinese = bool(re.search(rf"[{HAN}]", "".join(parts)))
                if chinese and parts and not (
                    re.search(r"[,，;；、|]\s*$", parts[-1]) or re.search(r"[,，;；、|]", line.text)
                    or (len(line.text) <= 20 and not re.search(r"[。！？：:]", line.text)
                        and previous.x <= line.x <= header.x + header.size * 5)
                ):
                    break
            parts.append(line.text)
            previous = line
        if parts:
            if marker is KEYWORDS and re.search(rf"[{HAN}]", "".join(parts)):
                return "\n".join(parts)
            return HAN_SPACE.sub("", clean(" ".join(parts)))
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
    prominent = [line for line in candidates if line.size >= max(
        12 if re.search(rf"[{HAN}]{{5}}", line.text) else 14, typical * 1.2, typical + 2
    ) and usable_title(line.text) and not CN_PUBLISHED.match(line.text)]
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
    return (title, group[-1].bottom) if len(title.split()) >= 2 or re.search(r"[\u3400-\u9fff]{4}", title) else ("", 0)


def page_authors(lines: list[Line], title_end: float, width: float, *, chinese: bool = False) -> tuple[str, ...]:
    for line in lines:
        if match := re.match(r"^(?:authors?|作\s*者)\s*[:：]\s*(.+)$", line.text, re.I):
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
    rows: list[list[Line]] = []
    for line in ordered:
        if not rows or line.y - rows[-1][0].y > 2.5:
            rows.append([])
        rows[-1].append(line)
    first_row = rows[0]
    if chinese:
        if not any(ABSTRACT.match(line.text) or KEYWORDS.match(line.text) for line in lines):
            return ()
        center = (min(line.x for line in first_row) + max(line.right for line in first_row)) / 2
        title_line = next((line for line in lines if line.bottom == title_end), None)
        expected_center = (title_line.x + title_line.right) / 2 if title_line else width / 2
        if abs(center - expected_center) > width * 0.13 and not BYLINE_MARK.match(first.text):
            return ()
        parts = [author_list(line.author_text or line.text) or author_list(line.text) for line in first_row]
        return distinct(name for part in parts for name in part) if all(parts) else ()
    names = []
    previous = first
    for group in rows:
        parts = [author_list(line.author_text or line.text) for line in sorted(group, key=lambda line: line.x)]
        if (not all(parts) or group[0].y - previous.y > 3.3 * first.size
                or any(abs(line.size - first.size) > max(1, first.size * 0.12) for line in group)):
            break
        fragment = [name for part in parts for name in part]
        if names and len(first_row) == 1 and len(fragment) == 1 and not previous.text.endswith(","):
            break
        names.extend(fragment)
        previous = group[-1]
    if not names:
        return ()
    if len(first_row) > 1:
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


def publication_year(xmp: Element, lines: list[Line], version_year: int | None) -> tuple[int | None, str]:
    def publication_date(tag: str) -> bool:
        return (tag.startswith(PRISM) and tag.partition("}")[2] in {"publicationDate", "coverDate"}) or tag == DCTERMS + "issued"

    values = []
    for node in xmp.iter():
        if publication_date(node.tag):
            values.append(node.text or "")
        values.extend(value for tag, value in node.attrib.items() if publication_date(tag))
    def valid_years(texts) -> set[int]:
        return {int(year) for value in texts for year in YEAR.findall(value) if int(year) <= date.today().year + 1}

    # Read front-matter dates only. References or copyright text in the body are not publication evidence.
    cutoff = min((line.y for line in lines if ABSTRACT.match(line.text)), default=250)
    printed = valid_years(line.text for line in lines if line.y < cutoff
                          and (PUBLISHED.match(line.text) or CONFERENCE.match(line.text) or CN_PUBLISHED.match(line.text)))
    embedded = valid_years(values)
    if len(embedded) == 1:
        chosen = next(iter(embedded))
        return chosen, ("PDF XMP 发表日期（首页日期另有记录）" if printed - embedded
                        else "首页发表说明与 XMP" if printed else "PDF XMP 发表日期")
    if len(embedded) > 1 or len(printed) > 1:
        return None, ""
    if printed:
        return printed.pop(), "首页发表说明"
    return (version_year, "原件 arXiv 版本日期") if version_year else (None, "")


def extract_metadata(document: pymupdf.Document) -> Metadata:
    info = document.metadata or {}
    xmp = xmp_root(document)
    first = document[0]
    lines = page_lines(first)
    header, title_end = page_title(lines, first.rect.height)
    stamp = ARXIV_STAMP.search(first.get_text())
    version_year = None
    identifier = stamp[1].lower() if stamp else None
    if stamp and stamp[2]:
        try:
            version_year = datetime.strptime(stamp[2], "%d %b %Y").year
        except ValueError:
            pass
    if version_year and version_year > date.today().year + 1:
        version_year = None
    year, year_detail = publication_year(xmp, lines, version_year)
    cutoff = min((line.y for line in lines if ABSTRACT.match(line.text)), default=first.rect.height * 0.45)
    doi_values = [DOI_LABEL.sub("", line.text) for line in lines if line.y < cutoff and DOI_LABEL.match(line.text)]
    for node in xmp.iter():
        if node.tag.startswith(PRISM) and node.tag.endswith("}doi"):
            doi_values.append(node.text or "")
        doi_values.extend(value for key, value in node.attrib.items() if key.startswith(PRISM) and key.endswith("}doi"))
    dois = {match[0].rstrip(".,;").casefold() for value in doi_values if (match := DOI.search(value))}
    sources = {}

    def original(field: str, value, detail: str):
        if value:
            sources[field] = {"kind": "original", "detail": detail}
        return value

    title = (original("title", next((name for item in xmp_values(xmp, "title") if (name := usable_title(item))), ""), "PDF XMP 标题")
             or original("title", usable_title(info.get("title") or ""), "PDF 文档属性")
             or original("title", header, "首页标题"))
    authors = distinct(name for item in xmp_values(xmp, "creator") for name in author_list(item, explicit=True))
    embedded_authors = author_list(info.get("author") or "", explicit=True)
    visible_authors = page_authors(lines, title_end, first.rect.width, chinese=bool(re.search(rf"[{HAN}]", header)))
    byline_detail = "PDF XMP 作者"
    for candidate, detail in ((embedded_authors, "PDF 文档属性"), (visible_authors, "首页署名")):
        known = {name.casefold() for name in authors}
        if known < {name.casefold() for name in candidate}:
            authors, byline_detail = candidate, detail
    original("authors", authors, byline_detail)
    original("year", year, year_detail)
    keyword_separator = r"[,，;；、•|\n]"
    visible_keywords = section_text(lines, KEYWORDS, 3)
    on_page = keyword_list(re.split(keyword_separator if re.search(rf"[{HAN}]", visible_keywords)
                                    else r"[,，;；、•·|\n]", visible_keywords))
    subjects = keyword_list(term for subject in xmp_values(xmp, "subject") for term in re.split(keyword_separator, subject))
    keywords = (original("keywords", on_page, "首页关键词栏") or original("keywords", subjects, "PDF XMP 主题词")
                or original("keywords", keyword_list(re.split(keyword_separator, info.get("keywords") or "")), "PDF 文档关键词"))
    abstract = section_text(lines, ABSTRACT, 30)
    abstract_detail = "首页摘要"
    if bad_text(abstract) or (len(abstract.split()) < 8 and not re.search(r"[\u3400-\u9fff]{12}", abstract)):
        subject = ABSTRACT.match(clean(info.get("subject") or ""))
        options = ((subject[1] if subject else ""), *xmp_values(xmp, "description"))
        abstract = next((value for value in options if len(value.split()) >= 12
                         and re.search(r"[.!?]$", value) and not bad_text(value)), "")
        abstract_detail = "PDF 摘要属性"
    original("abstract", abstract, abstract_detail)
    if not keywords and (keywords := generate_keywords(title, abstract)):
        sources["keywords"] = {"kind": "generated", "detail": "本地标题与摘要短语加权"}
    diagnostic = ""
    if not any(character.isalpha() for line in lines for character in line.text):
        diagnostic = "PDF 首页缺少可读文本层"
    elif any(bad_text(line.text) for line in lines):
        diagnostic = "PDF 首页文本层存在字符编码异常，缺失字段仅在有可靠依据时补全"
    return Metadata(title, authors, year, keywords, abstract, sources, identifier, diagnostic,
                    next(iter(dois)) if len(dois) == 1 else None)
