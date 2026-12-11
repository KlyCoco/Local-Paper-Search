"""Select and normalize keywords for the statistics page without rewriting metadata."""

import json
import re
import unicodedata

from paper_search.services.metadata_keywords import usable_generated_keyword
from paper_search.services.terms import keyword_labels

KEYWORD_LINE = re.compile(r"(?im)^\s*(?:关键词|关\s*键\s*词|key\s*words?|index terms)\s*[:：]\s*([^\r\n]+)")
SEPARATOR = re.compile(r"[;；、，,|]")


def statistics_keywords(keywords: str, sources: str, first_page: str) -> tuple[str, dict[str, str]]:
    values = json.loads(keywords) or []
    origin = json.loads(sources).get("keywords", {}).get("kind", "unknown")
    if origin in {"generated", "unknown"} and (match := KEYWORD_LINE.search(first_page)):
        explicit = [word.strip() for word in SEPARATOR.split(match[1]) if word.strip()]
        if len(explicit) >= 2:
            values, origin = explicit, "original"

    return origin, effective_keyword_labels(values, origin)


def effective_keyword_labels(values, origin: str) -> dict[str, str]:
    def clean(word):
        label = " ".join(unicodedata.normalize("NFKC", word).split())
        return re.sub(r"(?<=[\u3400-\u9fff]) (?=[\u3400-\u9fff])", "", label)

    terms = keyword_labels(clean(word) for word in values if isinstance(word, str))
    return {key: label for key, label in terms.items()
            if origin != "generated" or usable_generated_keyword(key)}
