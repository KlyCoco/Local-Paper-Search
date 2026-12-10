"""Select and normalize keywords for the statistics page without rewriting metadata."""

import json
import re
import unicodedata
from functools import lru_cache

from paper_search.services.metadata_keywords import STOP, keyword_analyzer
from paper_search.services.terms import normalize_keyword_key

KEYWORD_LINE = re.compile(r"(?im)^\s*(?:关键词|关\s*键\s*词|key\s*words?|index terms)\s*[:：]\s*([^\r\n]+)")
SEPARATOR = re.compile(r"[;；、，,|]")
CONNECTORS = {"对于", "关于", "为了", "从而", "以及", "与"}
HAN = re.compile(r"[\u3400-\u9fff]")


@lru_cache(maxsize=4096)
def incomplete_generated_phrase(key: str) -> bool:
    if key in STOP or key in CONNECTORS:
        return True
    if HAN.search(key):
        tokens = keyword_analyzer().tokenize(key)
        return len(tokens) > 1 and (tokens[0].term in CONNECTORS or tokens[-1].term in CONNECTORS)
    return False


def statistics_keywords(keywords: str, sources: str, first_page: str) -> tuple[str, dict[str, str]]:
    values = json.loads(keywords)
    origin = json.loads(sources).get("keywords", {}).get("kind", "unknown")
    if origin in {"generated", "unknown"} and (match := KEYWORD_LINE.search(first_page)):
        explicit = [word.strip() for word in SEPARATOR.split(match[1]) if word.strip()]
        if len(explicit) >= 2:
            values, origin = explicit, "original"

    terms = {}
    for word in values:
        label = " ".join(unicodedata.normalize("NFKC", word).split())
        label = re.sub(r"(?<=[\u3400-\u9fff]) (?=[\u3400-\u9fff])", "", label)
        key = normalize_keyword_key(label)
        if not key or (origin == "generated" and incomplete_generated_phrase(key)):
            continue
        terms.setdefault(key, label)
    return origin, terms
