"""Extract short phrases that occur in the paper's own title or abstract."""

import json
import re
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path

from paper_search.services.terms import DOMAIN_TERMS, STOP_WORDS, TermAnalyzer, normalize_key, normalize_keyword_key

HAN = re.compile(r"[\u3400-\u9fff]")

STOP = STOP_WORDS | frozenset("""
    a about above after all also an and any are as at be been being before both but by
    can compared could do does each for from had has have how however i if in including
    into is it its may more most must new no of on one only or other our over per results
    same show shows since so some such than that the their then there these they this
    those through to under unlike up use used using very via was we were what when
    where which while who will with without would worth you based approach approaches
    data different efficient experiments high large method methods multiple novel
    obtained paper papers performance present proposed propose recent significant
    simple study studies strong widely work works et al scale words datasets many
    achieve achieves attain attains create develop developed outperform perform performs
    provide provides remain remains state-of-the-art fewer
    以及 可以 通过 进行 基于 采用 研究 方法 提出 结果 表明 应用 一种 分别
""".split())
NUMERIC = re.compile(r"\d+(?:[x×]\d+)?(?:\.\d+)?$", re.I)
ACRONYM = re.compile(r"^(?:[A-Z]{2,}[A-Z0-9s-]*|[A-Z][a-z][A-Z][A-Za-z0-9-]*)$")
DEFINITION = re.compile(r"([A-Za-z][A-Za-z-]*(?:\s+[A-Za-z][A-Za-z-]*){1,6})\s*\(([A-Za-z]{2,10})\)")


@lru_cache(maxsize=1)
def known_chinese_terms() -> frozenset[str]:
    backend = Path(sys._MEIPASS) / "backend" if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[3]
    try:
        synonyms = json.loads((backend / "resources/synonyms.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        synonyms = {}
    terms = set(DOMAIN_TERMS)
    for term, aliases in synonyms.items():
        terms.update((term, *aliases))
    return frozenset(normalize_keyword_key(term) for term in terms if HAN.search(term))


def usable_generated_keyword(key: str) -> bool:
    # For unspaced Chinese text, retain only phrases covered by the existing domain vocabulary.
    return key not in STOP and (not HAN.search(key) or key in known_chinese_terms())


@lru_cache(maxsize=1)
def keyword_analyzer() -> TermAnalyzer:
    return TermAnalyzer({})


def phrases(text: str):
    tokens = keyword_analyzer().tokenize(text)
    run = []
    for token in tokens:
        if token.term in STOP or (len(token.term) == 1 and token.term.isalpha() and token.term.isascii()):
            run.clear()
            continue
        if run and text[run[-1].end:token.start].strip():
            run.clear()
        run.append(token)
        run = run[-3:]
        for size in range(1, len(run) + 1):
            group = run[-size:]
            if NUMERIC.fullmatch(group[0].term) or (size == 1 and (len(token.term) < 2 or re.match(r"^\d+-", token.term))):
                continue
            phrase = " ".join(text[group[0].start:token.end].split())
            key = normalize_key(phrase)
            if phrase and any(char.isalpha() for char in phrase) and len(phrase) <= 65 and usable_generated_keyword(key):
                yield key, phrase, size


def defined_terms(text: str):
    for phrase, short in DEFINITION.findall(text):
        initials = "".join(char for char in short if char.isupper())
        if len(initials) < 2:
            continue
        words = phrase.split()[-len(initials):]
        if "".join(word[0].upper() for word in words) == initials:
            yield " ".join(words), len(words)


def generate_keywords(title: str, abstract: str) -> tuple[str, ...]:
    scores = Counter()
    labels, sizes = {}, {}
    for text, field_weight in ((title, 5), (abstract, 1)):
        counts = Counter()
        for key, phrase, size in phrases(text):
            labels.setdefault(key, phrase)
            sizes[key] = size
            counts[key] += 1
        for key, count in counts.items():
            scores[key] += field_weight * min(count, 4) * (1 + 0.75 * (sizes[key] - 1))
    for label, size in defined_terms(abstract):
        key = normalize_key(label)
        labels.setdefault(key, label)
        sizes[key] = size
        scores[key] += 6
    selected = []
    def acronym(label):
        return ACRONYM.fullmatch(label) and (not title.isupper() or not label.isupper())

    def specificity(key):
        label = labels[key]
        return sizes[key] >= 2 or acronym(label) or not label.isascii()

    for key in sorted(scores, key=lambda item: (not specificity(item), -(scores[item] + (2 if acronym(labels[item]) else 0)),
                                                 -sizes[item], item)):
        if scores[key] < 2 or any(key in earlier or earlier in key for earlier in selected):
            continue
        selected.append(key)
        if len(selected) == 6:
            break
    return tuple(labels[key] for key in selected)
