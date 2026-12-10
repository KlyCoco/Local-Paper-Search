"""Merge source-verified arXiv evidence into fields parsed from a PDF."""

import re
from dataclasses import replace
from datetime import date

from paper_search.services.metadata_keywords import generate_keywords
from paper_search.services.structured import Metadata
from paper_search.services.terms import normalize_key


def title_key(value: str) -> str:
    return "".join(re.findall(r"[^\W_]+", normalize_key(value).replace("×", "x")))


def same_title(left: str, right: str) -> bool:
    key = title_key(left)
    return len(key) >= 12 and key == title_key(right)


def with_arxiv_metadata(parsed: Metadata | None, arxiv: dict) -> Metadata:
    parsed = parsed or Metadata("")
    sources = parsed.sources.copy()
    citation = f"arXiv {arxiv['identifier']}"
    values = {}
    for name in ("title", "authors", "abstract"):
        if value := arxiv.get(name):
            values[name] = tuple(value) if name == "authors" else value
            sources[name] = {"kind": "external", "detail": citation}
    if not parsed.year:
        try:
            year = date.fromisoformat(arxiv.get("submitted_at", "")[:10]).year
        except ValueError:
            pass
        else:
            if 1900 <= year <= date.today().year + 1:
                values["year"] = year
                sources["year"] = {"kind": "external", "detail": f"{citation} 首次提交年份"}
    if not parsed.keywords or parsed.sources.get("keywords", {}).get("kind") == "generated":
        if keywords := generate_keywords(values.get("title", parsed.title), values.get("abstract", parsed.abstract)):
            values["keywords"] = keywords
            sources["keywords"] = {"kind": "generated", "detail": "本地标题与摘要短语加权"}
    return replace(parsed, **values, sources=sources)
