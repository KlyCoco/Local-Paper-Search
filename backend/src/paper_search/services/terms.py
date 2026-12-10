"""Shared tokenizer with original-string offsets and optional query expansion."""

import json
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import jieba

ASCII_WORD = r"[a-z0-9]+(?:[._+-][a-z0-9]+)*"
ASCII_PART = re.compile(r"[a-z0-9]+")
HAN_RUN = r"[\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U000323af]+"
PLAIN_TOKEN = re.compile(f"{HAN_RUN}|{ASCII_WORD}|[^\\W_]", re.UNICODE)
DOMAIN_TERMS = ("TF-IDF", "关键词共现", "同义词扩展", "查询延迟", "逐篇扫描")
FILLERS = (
    "好像是",
    "好像讲过",
    "我记得有篇",
    "我记得有一篇",
    "我记得",
    "帮我找一下",
    "帮我找",
    "有一篇",
    "有篇",
    "讲的是",
    "好像",
    "那个",
    "关于",
)
STOP_WORDS = frozenset({
    "的", "了", "是", "一个", "一下", "吗", "呢", "啊", "吧", "讲", "说", "有", "篇",
    "与", "和", "并", "及", "以及", "并且", "或", "或者", "而", "而且", "但", "但是", "用", "做",
})
NORMAL_UNIT = re.compile(r"\s+|[^\S\r\n]|.", re.DOTALL)


KEYWORD_ALIASES: dict[str, str] = {
    "graph neural networks": "graph neural network",
}


def normalize_key(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def normalize_keyword_key(value: str) -> str:
    key = normalize_key(value)
    return KEYWORD_ALIASES.get(key, key)


def keyword_labels(values):
    """Map comparison keys to the first user-visible spelling, in input order."""
    labels = {}
    for value in values:
        key = normalize_keyword_key(value)
        if key:
            labels.setdefault(key, value)
    return labels


@dataclass(frozen=True, slots=True)
class Token:
    term: str
    start: int
    end: int


def _normalized_with_offsets(text: str) -> tuple[str, list[int], list[int]]:
    pieces = []
    starts = []
    ends = []
    index = 0
    while index < len(text):
        start = index
        match = NORMAL_UNIT.match(text, index)
        index = match.end()
        if match[0].isspace():
            breaks = match[0].replace("\r\n", "\n").replace("\r", "\n").count("\n")
            piece = "\n" if breaks >= 2 else " "
        else:
            while index < len(text) and unicodedata.category(text[index]).startswith("M"):
                index += 1
            piece = unicodedata.normalize("NFKC", text[start:index]).casefold()
        pieces.append(piece)
        starts.extend([start] * len(piece))
        ends.extend([index] * len(piece))
    return "".join(pieces), starts, ends


def _bounded_term(term: str) -> str:
    left = r"(?<![a-z0-9])" if re.fullmatch("[a-z0-9]", term[0]) else ""
    right = r"(?![a-z0-9])" if re.fullmatch("[a-z0-9]", term[-1]) else ""
    return left + re.escape(term) + right


class TermAnalyzer:
    def __init__(self, synonyms: dict[str, list[str]]):
        groups: dict[str, set[str]] = defaultdict(set)
        for word, aliases in synonyms.items():
            group = {normalize_key(term) for term in (word, *aliases)} - {""}
            for term in group:
                groups[term].update(group - {term})
        self._aliases = {term: tuple(sorted(aliases)) for term, aliases in groups.items()}
        protected = set(groups) | {normalize_key(term) for term in DOMAIN_TERMS}
        self._protected_terms = frozenset(protected)
        self._protected = self._pattern(protected)
        self._query_pattern = self._pattern(protected | set(FILLERS))
        self._jieba = jieba.Tokenizer()

    @staticmethod
    def _pattern(terms: set[str]) -> re.Pattern:
        return re.compile("|".join(_bounded_term(term) for term in sorted(terms, key=lambda t: (-len(t), t))))

    @classmethod
    def from_file(cls, path: Path) -> "TermAnalyzer":
        return cls(json.loads(path.read_text(encoding="utf-8")))

    def _plain_spans(self, text: str, start: int, end: int):
        for match in PLAIN_TOKEN.finditer(text, start, end):
            value = match[0]
            if re.fullmatch(HAN_RUN, value):
                for term, left, right in self._jieba.tokenize(value, HMM=False):
                    yield term, match.start() + left, match.start() + right
            else:
                yield value, match.start(), match.end()

    def _spans(self, text: str, fuzzy: bool):
        pattern = self._query_pattern if fuzzy else self._protected
        cursor = 0
        for match in pattern.finditer(text):
            yield from self._plain_spans(text, cursor, match.start())
            if not fuzzy or match[0] not in FILLERS:
                yield match[0], match.start(), match.end()
            cursor = match.end()
        yield from self._plain_spans(text, cursor, len(text))

    @staticmethod
    def _subtokens(term: str, start: int, end: int):
        parts = tuple(ASCII_PART.finditer(term))
        if len(parts) < 2:
            return
        for part in parts:
            if part[0] != term:
                yield part[0], start + part.start(), start + part.end()

    def _overlaps(self, text: str, start: int, end: int):
        for pos in range(start + 1, end):
            match = self._protected.match(text, pos)
            if match is not None and match.end() > end:
                yield match[0], match.start(), match.end()

    def tokenize(self, text: str, *, fuzzy: bool = False, include_subtokens: bool = False) -> tuple[Token, ...]:
        normalized, starts, ends = _normalized_with_offsets(text)
        tokens = []
        seen = set()
        for term, start, end in self._spans(normalized, fuzzy):
            if fuzzy and term in STOP_WORDS:
                continue
            key = (term, starts[start], ends[end - 1])
            if not include_subtokens or key not in seen:
                tokens.append(Token(*key))
                if include_subtokens:
                    seen.add(key)
            if include_subtokens:
                for sub_term, sub_start, sub_end in self._subtokens(term, start, end):
                    sub_key = (sub_term, starts[sub_start], ends[sub_end - 1])
                    if sub_key not in seen:
                        tokens.append(Token(*sub_key))
                        seen.add(sub_key)
                if term in self._protected_terms and end - start > 1:
                    for ov_term, ov_start, ov_end in self._overlaps(normalized, start, end):
                        ov_key = (ov_term, starts[ov_start], ends[ov_end - 1])
                        if ov_key not in seen:
                            tokens.append(Token(*ov_key))
                            seen.add(ov_key)
        return tuple(tokens)

    def query_weights(self, text: str, mode: str) -> dict[str, float]:
        fuzzy = mode == "fuzzy"
        weights = {token.term: 1.0 for token in self.tokenize(text, fuzzy=fuzzy)}
        if fuzzy:
            for term in tuple(weights):
                for alias in self._aliases.get(term, ()):
                    weights.setdefault(alias, 0.5)
        return weights
