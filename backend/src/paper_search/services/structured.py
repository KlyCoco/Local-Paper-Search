import csv
import io
import re
from collections.abc import Iterator
from dataclasses import dataclass

from paper_search.errors import ImportFailure

FIELDS = ("title", "authors", "year", "keywords", "abstract")


@dataclass(frozen=True)
class Metadata:
    title: str
    authors: tuple[str, ...] = ()
    year: int | None = None
    keywords: tuple[str, ...] = ()
    abstract: str = ""

    def record_text(self) -> str:
        fields = (self.title, "; ".join(self.authors), str(self.year or ""),
                  "; ".join(self.keywords), self.abstract)
        return "\n".join(filter(None, fields))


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
    title = fields.get("title", "").strip()
    if not title:
        raise ImportFailure("title 不能为空")
    year = fields.get("year", "").strip()
    if year and (not re.fullmatch(r"[0-9]{1,4}", year) or not int(year)):
        raise ImportFailure("year 须为公历年份或留空")
    return Metadata(
        title=title,
        authors=tuple(item.strip() for item in fields.get("authors", "").split(";") if item.strip()),
        year=int(year) if year else None,
        keywords=tuple(item.strip() for item in fields.get("keywords", "").split(";") if item.strip()),
        abstract=fields.get("abstract", "").strip(),
    )


def csv_records(text: str) -> Iterator[tuple[int, Metadata | ImportFailure]]:
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        headers = [value.strip().lower() for value in next(reader, [])]
    except csv.Error as error:
        raise ImportFailure(f"CSV 表头无效（{error}）") from error
    if len(headers) != len(FIELDS) or set(headers) != set(FIELDS):
        raise ImportFailure(f"CSV 表头须包含 {','.join(FIELDS)}")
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
    if not number:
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
