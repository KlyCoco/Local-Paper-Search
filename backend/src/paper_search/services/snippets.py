"""Pick original text and its parser-provided location using posting offsets."""

import re
from collections import defaultdict

from .documents import Location
from .index import FIELD_WEIGHTS, Fragment, Posting

SENTENCE_END = re.compile(r"[。！？!?；;]+|\.(?=\s|$)|(?:\r\n|\r(?!\n)|\n)[^\S\r\n]*(?:\r\n|\r(?!\n)|\n)+")
LINE_WRAP = re.compile(r"[^\S\r\n]*(?:\r\n|\r(?!\n)|\n)[^\S\r\n]*")


def _sentences(text: str):
    start = 0
    for match in SENTENCE_END.finditer(text):
        end = match.start() if match[0][0] in "\r\n" else match.end()
        if start < end:
            yield start, end
        start = match.end()
    if start < len(text):
        yield start, len(text)


def _best_match(fragments, occurrences, original_terms):
    best = None
    best_key = None
    for fragment_id, hits in sorted(occurrences.items()):
        fragment = fragments[fragment_id]
        spans = list(_sentences(fragment.text))
        if not any(start <= left and right <= end for start, end in spans for _, left, right in hits):
            spans = [(0, len(fragment.text))]
        for start, end in spans:
            terms = {term for term, left, right in hits if start <= left and right <= end}
            if not terms:
                continue
            key = (
                fragment.field == "body", len(terms), len(terms & original_terms),
                FIELD_WEIGHTS[fragment.field], -fragment_id, -start,
            )
            if best_key is None or key > best_key:
                best = (fragment_id, start, end)
                best_key = key
    return best


def describe_matches(matches: dict[str, Posting], fragments: tuple[Fragment, ...],
                     original_terms: set[str], record_number: int | None):
    position = Location("record", record_number) if record_number is not None else None
    if not matches:
        return "", [], position

    occurrences = defaultdict(list)
    for term, posting in matches.items():
        for hit in posting.occurrences:
            occurrences[hit.fragment].append((term, hit.start, hit.end))

    fragment_id, start, end = _best_match(fragments, occurrences, original_terms)
    fragment = fragments[fragment_id]
    spellings = {}
    for term, left, right in sorted(occurrences[fragment_id], key=lambda hit: hit[1]):
        if start <= left and right <= end:
            spellings.setdefault(term, LINE_WRAP.sub(" ", fragment.text[left:right]))
    for term, posting in matches.items():
        hit = posting.occurrences[0]
        spellings.setdefault(term, LINE_WRAP.sub(" ", fragments[hit.fragment].text[hit.start:hit.end]))
    return fragment.text[start:end].strip(), list(spellings.values()), position or fragment.location
