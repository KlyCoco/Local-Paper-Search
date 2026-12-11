import csv
import hashlib
import io
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from paper_search.errors import ImportFailure

FIELDS = ("title", "authors", "year", "keywords", "abstract")
# Candidate delimiters probed in order; the first whose header line yields the required
# fields wins. Comma is the conventional default and stays last as a fallback.
CSV_DELIMITERS = ("\t", ";", "|", ",")


@dataclass(frozen=True)
class Metadata:
    title: str
    authors: tuple[str, ...] = ()
    year: int | None = None
    keywords: tuple[str, ...] = ()
    abstract: str = ""
    sources: dict[str, dict[str, str]] = field(default_factory=dict, compare=False, repr=False)
    arxiv_id: str | None = field(default=None, compare=False, repr=False)
    diagnostic: str = field(default="", compare=False, repr=False)
    doi: str | None = field(default=None, compare=False, repr=False)

    def record_text(self) -> str:
        fields = (self.title, "; ".join(self.authors), str(self.year or ""),
                  "; ".join(self.keywords), self.abstract)
        return "\n".join(filter(None, fields))


def _normalize_newlines(value: str) -> str:
    return value.replace("\r\n", "\n").replace("\r", "\n")


def metadata_digest(metadata: Metadata) -> str:
    payload = {
        "title": _normalize_newlines(metadata.title),
        "authors": [_normalize_newlines(name) for name in metadata.authors],
        "year": metadata.year,
        "keywords": [_normalize_newlines(keyword) for keyword in metadata.keywords],
        "abstract": _normalize_newlines(metadata.abstract),
    }
    canonical = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def decode_text(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ImportFailure("文本编码无效，请保存为 UTF-8") from error


def is_structured_txt(text: str) -> bool:
    first = text.lstrip().partition("\n")[0]
    key, equals, _ = first.partition("=")
    return bool(equals and key.strip().lower() in FIELDS)


def metadata_from_fields(fields: dict[str, str]) -> Metadata:
    title = _normalize_newlines(fields.get("title", "")).strip()
    if not title:
        raise ImportFailure("title 不能为空")
    year = fields.get("year", "").strip()
    if year and (not re.fullmatch(r"[0-9]{1,4}", year) or not int(year)):
        raise ImportFailure("year 须为公历年份或留空")
    return Metadata(
        title=title,
        authors=tuple(item.strip() for item in _normalize_newlines(fields.get("authors", "")).split(";") if item.strip()),
        year=int(year) if year else None,
        keywords=tuple(item.strip() for item in _normalize_newlines(fields.get("keywords", "")).split(";") if item.strip()),
        abstract=_normalize_newlines(fields.get("abstract", "")).strip(),
    )


def _normalize_header(value: str) -> str:
    # decode_text already strips a leading UTF-8 BOM; this keeps csv_records usable
    # when called directly with text that still carries one.
    return value.strip().lstrip("\ufeff").lower()


def _detect_delimiter(text: str) -> str:
    first_line = text.partition("\n")[0]
    for delimiter in CSV_DELIMITERS:
        if set(FIELDS).issubset({_normalize_header(part) for part in first_line.split(delimiter)}):
            return delimiter
    return ","


def csv_records(text: str, *, allow_empty: bool = False) -> Iterator[tuple[int, Metadata | ImportFailure]]:
    text = text.lstrip("\ufeff")
    delimiter = _detect_delimiter(text)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    try:
        headers = [_normalize_header(value) for value in next(reader, [])]
    except csv.Error as error:
        raise ImportFailure(f"CSV 表头无效（{error}）") from error
    if any(not header for header in headers):
        raise ImportFailure("CSV 表头不能包含空列名")
    if len(headers) != len(set(headers)):
        raise ImportFailure("CSV 表头字段不能重复")
    missing = [field for field in FIELDS if field not in headers]
    if missing:
        raise ImportFailure(f"CSV 表头缺少必需字段：{'、'.join(missing)}（当前表头：{', '.join(headers)}）")
    number = 0
    while True:
        try:
            values = next(reader)
        except StopIteration:
            break
        except csv.Error as error:
            number += 1
            yield number, ImportFailure(f"CSV 记录格式无效（{error}）")
            continue
        if not values:
            continue
        number += 1
        try:
            if len(values) != len(headers):
                raise ImportFailure("CSV 记录的字段数与表头不符")
            yield number, metadata_from_fields(dict(zip(headers, values)))
        except ImportFailure as error:
            yield number, error
    if not number and not allow_empty:
        raise ImportFailure("CSV 没有文献记录")


def txt_records(text: str) -> Iterator[tuple[int, Metadata | ImportFailure]]:
    blocks = re.split(r"\n[^\S\n]*\n", text.strip().replace("\r\n", "\n").replace("\r", "\n"))
    for number, block in enumerate(filter(str.strip, blocks), start=1):
        try:
            fields = {}
            for line in block.splitlines():
                key, equals, value = line.partition("=")
                key = key.strip().lower()
                if not equals or key not in FIELDS or key in fields:
                    raise ImportFailure("模板 TXT 每行须使用互不重复的已知字段名=值")
                fields[key] = value
            yield number, metadata_from_fields(fields)
        except ImportFailure as error:
            yield number, error
