"""Immutable search snapshots backed by sorted, singly linked posting lists."""

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import lru_cache
from types import MappingProxyType

from .documents import Document, Location
from .terms import TermAnalyzer, Token, normalize_key, normalize_keyword_key

FIELD_WEIGHTS = {"title": 3, "keywords": 3, "abstract": 2, "body": 1}


@dataclass(frozen=True, slots=True)
class Fragment:
    text: str
    field: str
    location: Location | None = None


@dataclass(frozen=True, slots=True)
class Occurrence:
    fragment: int
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class Posting:
    paper_id: int
    field_counts: tuple[tuple[str, int], ...]
    occurrences: tuple[Occurrence, ...]


@dataclass(slots=True)
class _Node:
    posting: Posting
    next: "_Node | None" = None


class PostingList:
    __slots__ = ("_head", "_tail", "_length")

    def __init__(self):
        self._head = self._tail = None
        self._length = 0

    def _append(self, posting: Posting):
        node = _Node(posting)
        if self._tail is None:
            self._head = node
        else:
            self._tail.next = node
        self._tail = node
        self._length += 1

    def __len__(self):
        return self._length

    def __iter__(self):
        node = self._head
        while node is not None:
            yield node.posting
            node = node.next


@dataclass(frozen=True, slots=True)
class PreparedDocument:
    document: Document
    fragments: tuple[Fragment, ...]
    tokens: tuple[tuple[Token, ...], ...]


@dataclass(frozen=True, slots=True)
class SearchIndex:
    analyzer: TermAnalyzer
    documents: Mapping[int, Document]
    fragments: Mapping[int, tuple[Fragment, ...]]
    postings: Mapping[str, PostingList]
    authors: Mapping[str, frozenset[int]]
    keywords: Mapping[str, frozenset[int]]


def _fragments(document: Document):
    if document.title:
        yield Fragment(document.title, "title")
    for keyword in document.keywords:
        if keyword:
            yield Fragment(keyword, "keywords")
    if document.abstract:
        yield Fragment(document.abstract, "abstract")
    for segment in document.segments:
        if segment.text:
            yield Fragment(segment.text, "body", segment.location)


def prepare_documents(documents: Iterable[Document], analyzer: TermAnalyzer):
    # Repeated original text shares token offsets during a build, including benchmark corpora.
    tokenize = lru_cache(maxsize=4096)(lambda text: analyzer.tokenize(text, include_subtokens=True))
    for document in documents:
        fragments = tuple(_fragments(document))
        yield PreparedDocument(document, fragments, tuple(tokenize(fragment.text) for fragment in fragments))


def build_index(documents: Iterable[Document], analyzer: TermAnalyzer) -> SearchIndex:
    return build_prepared_index(prepare_documents(documents, analyzer), analyzer)


def _add_values(reverse_map, values, paper_id: int, normalizer=normalize_key):
    for value in values:
        key = normalizer(value)
        if key:
            reverse_map[key].add(paper_id)


def _readonly_reverse_map(reverse_map):
    return MappingProxyType({key: frozenset(ids) for key, ids in reverse_map.items()})


def build_prepared_index(prepared: Iterable[PreparedDocument], analyzer: TermAnalyzer) -> SearchIndex:
    documents = {}
    fragments = {}
    postings = {}
    authors = defaultdict(set)
    keywords = defaultdict(set)
    for item in sorted(prepared, key=lambda entry: entry.document.paper_id):
        document = item.document
        paper_id = document.paper_id
        if paper_id in documents:
            raise ValueError(f"重复的活动文献编号: {paper_id}")
        documents[paper_id] = document
        fragments[paper_id] = item.fragments
        _add_values(authors, document.authors, paper_id)
        _add_values(keywords, document.keywords, paper_id, normalize_keyword_key)

        counts = defaultdict(Counter)
        references = defaultdict(list)
        for fragment_id, (fragment, tokens) in enumerate(zip(item.fragments, item.tokens, strict=True)):
            for token in tokens:
                counts[token.term][fragment.field] += 1
                references[token.term].append(Occurrence(fragment_id, token.start, token.end))

        for term, field_counts in counts.items():
            posting_list = postings.get(term)
            if posting_list is None:
                posting_list = postings[term] = PostingList()
            posting_list._append(Posting(paper_id, tuple(field_counts.items()), tuple(references[term])))

    return SearchIndex(
        analyzer, MappingProxyType(documents), MappingProxyType(fragments), MappingProxyType(postings),
        _readonly_reverse_map(authors), _readonly_reverse_map(keywords),
    )
