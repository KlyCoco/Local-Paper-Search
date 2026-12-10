"""Candidate retrieval, ranking and paged search over one search snapshot."""

from collections import defaultdict
from dataclasses import dataclass
from math import fsum, log
from typing import Literal

from .documents import Document
from .index import FIELD_WEIGHTS, Posting, SearchIndex
from .snippets import describe_matches
from .terms import normalize_key, normalize_keyword_key


class InvalidSearchQuery(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class SearchFilters:
    keyword: str = ""
    author: str = ""
    year_from: int | None = None
    year_to: int | None = None

    def __post_init__(self):
        if self.year_from is not None and self.year_to is not None and self.year_from > self.year_to:
            raise InvalidSearchQuery("起始年份不能大于结束年份")
        object.__setattr__(self, "keyword", normalize_keyword_key(self.keyword))
        object.__setattr__(self, "author", normalize_key(self.author))

    def matches_year(self, year: int | None) -> bool:
        if self.year_from is None and self.year_to is None:
            return True
        return year is not None and (
            (self.year_from is None or year >= self.year_from)
            and (self.year_to is None or year <= self.year_to)
        )


@dataclass(frozen=True, slots=True)
class SearchQuery:
    text: str = ""
    mode: Literal["exact", "fuzzy"] = "fuzzy"
    filters: SearchFilters = SearchFilters()
    page: int = 1
    page_size: int = 20

    def __post_init__(self):
        if self.mode not in ("exact", "fuzzy"):
            raise InvalidSearchQuery("mode 必须是 exact 或 fuzzy")
        if self.page < 1 or not 1 <= self.page_size <= 100:
            raise InvalidSearchQuery("page 必须大于等于 1，page_size 必须介于 1 与 100 之间")


@dataclass(frozen=True, slots=True)
class RankedHit:
    document: Document
    score: float
    matches: dict[str, Posting]


def _intersection(left, right):
    left = iter(left)
    right = iter(right)
    first, second = next(left, None), next(right, None)
    while first is not None and second is not None:
        if first < second:
            first = next(left, None)
        elif second < first:
            second = next(right, None)
        else:
            yield first
            first, second = next(left, None), next(right, None)


def _exact_ids(index: SearchIndex, terms) -> set[int]:
    lists = [index.postings.get(term) for term in terms]
    if any(postings is None for postings in lists):
        return set()
    lists.sort(key=len)
    ids = [posting.paper_id for posting in lists[0]]
    for postings in lists[1:]:
        ids = list(_intersection(ids, (posting.paper_id for posting in postings)))
        if not ids:
            break
    return set(ids)


def candidate_ids(index: SearchIndex, *, terms, mode: str, filters: SearchFilters,
                  has_text: bool = True) -> set[int]:
    if not has_text:
        candidates = set(index.documents)
    elif not terms:
        return set()
    elif mode == "exact":
        candidates = _exact_ids(index, terms)
    else:
        candidates = {
            posting.paper_id for term in terms for posting in index.postings.get(term, ())
        }
    if filters.keyword:
        candidates.intersection_update(index.keywords.get(filters.keyword, ()))
    if filters.author:
        candidates.intersection_update(index.authors.get(filters.author, ()))
    if filters.year_from is not None or filters.year_to is not None:
        candidates = {
            paper_id for paper_id in candidates if filters.matches_year(index.documents[paper_id].year)
        }
    return candidates


def rank(index: SearchIndex, query: SearchQuery) -> list[RankedHit]:
    weights = index.analyzer.query_weights(query.text, query.mode)
    candidates = candidate_ids(
        index, terms=weights, mode=query.mode, filters=query.filters, has_text=bool(query.text.strip()),
    )
    if not candidates:
        return []
    matches = defaultdict(dict)
    scores = defaultdict(list)
    for term, weight in weights.items():
        postings = index.postings.get(term)
        if postings is None:
            continue
        idf = log((len(index.documents) + 1) / (len(postings) + 1)) + 1
        for posting in postings:
            if posting.paper_id in candidates:
                matches[posting.paper_id][term] = posting
                scores[posting.paper_id].append(weight * idf * fsum(
                    FIELD_WEIGHTS[field] * (1 + log(frequency)) for field, frequency in posting.field_counts
                ))
    result = [
        RankedHit(index.documents[paper_id], fsum(scores.get(paper_id, ())), matches.get(paper_id, {}))
        for paper_id in candidates
    ]
    result.sort(key=lambda hit: (-hit.score, hit.document.paper_id))
    return result


def search(index: SearchIndex, query: SearchQuery) -> dict:
    hits = rank(index, query)
    original_terms = {token.term for token in index.analyzer.tokenize(query.text, fuzzy=query.mode == "fuzzy")}
    start = (query.page - 1) * query.page_size
    items = []
    for hit in hits[start:start + query.page_size]:
        document = hit.document
        snippet, matched, location = describe_matches(
            hit.matches, index.fragments[document.paper_id], original_terms, document.record_number,
        )
        page = location.page if location is not None else None
        preview_url = None
        if page is not None and document.has_preview:
            preview_url = f"/api/v1/papers/{document.paper_id}/versions/{document.version}/preview?page={page}"
        items.append({
            "paper_id": document.paper_id, "title": document.title, "authors": list(document.authors),
            "year": document.year, "score": hit.score, "matched_terms": matched, "snippet": snippet,
            "version": document.version, "page": page,
            "location": location.as_dict() if location is not None else None, "preview_url": preview_url,
        })
    return {"items": items, "total": len(hits), "page": query.page, "page_size": query.page_size}
