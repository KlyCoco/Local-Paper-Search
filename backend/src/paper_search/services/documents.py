"""Versioned input shared by the parser, search and sample host."""

from dataclasses import dataclass
from typing import Literal

LocationKind = Literal["pdf_page", "slide", "preview_page", "record"]
LOCATION_KINDS = {"pdf_page", "slide", "preview_page", "record"}


@dataclass(frozen=True, slots=True)
class Location:
    kind: LocationKind
    number: int

    def __post_init__(self):
        if self.kind not in LOCATION_KINDS:
            raise ValueError(f"未知的片段位置类型: {self.kind}")
        positive_int(self.number, "location.number")

    @property
    def page(self) -> int | None:
        return None if self.kind == "record" else self.number

    def as_dict(self) -> dict:
        return {"kind": self.kind, "number": self.number}


def positive_int(value, field: str) -> int:
    if type(value) is not int or value < 1:
        raise ValueError(f"{field} 必须是正整数")
    return value


@dataclass(frozen=True, slots=True)
class Segment:
    text: str
    location: Location | None = None

    @classmethod
    def from_record(cls, raw: dict) -> "Segment":
        position = raw.get("location")
        location = Location(position["kind"], position["number"]) if position is not None else None
        page = raw.get("page")
        if page is not None:
            positive_int(page, "page")
        if location is not None and page != location.page:
            raise ValueError("片段的 page 和 location 不一致")
        return cls(raw["text"], location)


@dataclass(frozen=True, slots=True)
class Document:
    paper_id: int
    version: int
    title: str
    authors: tuple[str, ...] = ()
    year: int | None = None
    keywords: tuple[str, ...] = ()
    abstract: str | None = None
    segments: tuple[Segment, ...] = ()
    record_number: int | None = None
    has_preview: bool = False

    def __post_init__(self):
        positive_int(self.paper_id, "paper_id")
        positive_int(self.version, "version")
        record_numbers = {
            segment.location.number
            for segment in self.segments
            if segment.location is not None and segment.location.kind == "record"
        }
        if self.record_number is not None:
            record_numbers.add(positive_int(self.record_number, "record_number"))
        if len(record_numbers) > 1:
            raise ValueError("同一篇文献的片段记录号不一致")
        if record_numbers:
            object.__setattr__(self, "record_number", next(iter(record_numbers)))

    @classmethod
    def from_record(cls, raw: dict, *, sample: bool = False) -> "Document":
        return cls(
            paper_id=raw["paper_id"],
            version=raw.get("version", 1) if sample else raw["version"],
            title=raw["title"],
            authors=tuple(raw.get("authors", ())),
            year=raw.get("year"),
            keywords=tuple(raw.get("keywords", ())),
            abstract=raw.get("abstract"),
            segments=tuple(Segment.from_record(segment) for segment in raw.get("text_segments", ())),
            record_number=raw.get("record_number"),
            has_preview=raw.get("has_preview", False),
        )


def load_samples(path) -> list[Document]:
    import json

    with path.open(encoding="utf-8") as source:
        return [Document.from_record(record, sample=True) for record in json.load(source)]
