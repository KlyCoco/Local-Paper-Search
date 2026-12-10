import re
from collections import Counter, defaultdict
from dataclasses import asdict, replace
from datetime import UTC, datetime
from math import fsum, log, sqrt
from threading import Lock

from paper_search.database import Database
from paper_search.errors import LibraryError
from paper_search.services.index import FIELD_WEIGHTS
from paper_search.services.rss import ARXIV_RECENT, DEFAULT_FEEDS, Article, Feed, FeedError, arxiv_id, configured_feeds, fetch_articles, web_url
from paper_search.services.terms import STOP_WORDS, TermAnalyzer, normalize_key

ITEM_LIMIT = 20
MIN_SIMILARITY = 0.08
MAX_REFERENCES = 3
MAX_MATCHES = 5
STOP_TERMS = STOP_WORDS | frozenset("""
    about after all also an and any are as at be been being both but by can could
    each for from had has have how if in into is it its may more most new no of
    on one only or other our over same should show than that the their them then
    there these they this those through to under use used using very via was we
    were what when where which while who will with would you
    approach approaches fine fine-tuning model models paper papers pre pre-trained
    pretrained propose proposed results study studies task tasks task-specific
    train trained training work
    based different however including method methods novel performance therefore
""".split())


def deduplicate(articles: list[Article]) -> list[Article]:
    distinct = {}
    for article in articles:
        identifier = arxiv_id(article.url)
        key = f"https://arxiv.org/abs/{identifier}" if identifier else article.url
        if identifier:
            article = replace(article, url=key)
        previous = distinct.get(key)
        if previous is not None:
            if (previous.published_at or "") >= (article.published_at or ""):
                article, previous = previous, article
            article = replace(article, abstract=article.abstract or previous.abstract,
                              authors=article.authors or previous.authors,
                              categories=tuple(dict.fromkeys(article.categories + previous.categories)))
        distinct[key] = article
    return list(distinct.values())


def canonical_term(term: str) -> str:
    if term.isascii() and term.isalpha() and len(term) > 5:
        if term.endswith("ies") and term not in {"series", "species"}:
            return term[:-3] + "y"
        if term.endswith(("ers", "ions", "ments", "grams", "graphs", "networks", "datasets", "vectors")):
            return term[:-1]
    return term


def term_frequencies(analyzer: TermAnalyzer, title: str, abstract: str, keywords=()) -> Counter:
    weights = Counter()
    for field, values in (("title", (title,)), ("abstract", (abstract,)), ("keywords", keywords)):
        counts = Counter(canonical_term(token.term) for text in values for token in analyzer.tokenize(text, include_subtokens=True)
                         if len(token.term) > 1 and not token.term.isdigit() and token.term not in STOP_TERMS)
        for term, count in counts.items():
            weights[term] += FIELD_WEIGHTS[field] * (1 + log(count))
    return weights


def inferred_interests(papers: list[dict], analyzer: TermAnalyzer) -> list[str]:
    candidates = Counter()
    for paper in papers:
        for term, weight in term_frequencies(analyzer, paper["title"], paper["abstract"], paper["keywords"]).items():
            candidates[term] += min(weight, 6)
        for keyword in {normalize_key(word) for word in paper["keywords"]} - STOP_TERMS - {""}:
            candidates[keyword] += 8
    return sorted(candidates, key=lambda term: (-candidates[term], term))[:16]


def unit_vector(weights: Counter, idf: dict[str, float]) -> dict[str, float]:
    weighted = {term: count * idf[term] for term, count in weights.items()}
    norm = sqrt(fsum(value * value for value in weighted.values()))
    return {term: value / norm for term, value in weighted.items()}


def matching_keywords(article: Article, paper: dict, contributions: dict[str, float]) -> list[str]:
    text = normalize_key(f"{article.title} {article.abstract}")
    phrases = {}
    for keyword in paper["keywords"]:
        term = normalize_key(keyword)
        if len(term) < 2:
            continue
        # Preserve Chinese phrase matches and require word boundaries on ASCII ends.
        left = r"(?<![a-z0-9])" if term[0].isascii() and term[0].isalnum() else ""
        right = r"(?![a-z0-9])" if term[-1].isascii() and term[-1].isalnum() else ""
        if re.search(left + re.escape(term) + right, text):
            phrases.setdefault(term, keyword)
    terms = sorted(contributions, key=lambda term: (-contributions[term], term))
    return (list(phrases.values()) + [term for term in terms if term not in phrases])[:MAX_MATCHES]


def latest_articles(articles: list[Article]) -> list[Article]:
    latest = sorted(articles, key=lambda article: article.url)
    latest.sort(key=lambda article: article.published_at or "", reverse=True)
    return latest


def display_article(article: dict) -> dict:
    return article | {"relevance": None, "reason": "", "matched_keywords": [], "related_papers": []}


def rank_articles(articles: list[Article], papers: list[dict], analyzer: TermAnalyzer, interests=()) -> list[dict]:
    latest = latest_articles(articles)
    if not papers and not interests:
        return [display_article(asdict(article)) | {"reason": "本地文献库为空，按订阅发布日期展示。"}
                for article in latest[:ITEM_LIMIT]]

    own_titles = {normalize_key(paper["title"]) for paper in papers}
    candidates = [article for article in latest if normalize_key(article.title) not in own_titles]
    if not candidates:
        return []
    profiles = [*papers]
    if interests:
        profiles.append({"paper_id": None, "title": "", "abstract": "", "keywords": interests})
    local_terms = [term_frequencies(analyzer, paper["title"], paper["abstract"], paper["keywords"])
                   for paper in profiles]
    feed_terms = [term_frequencies(analyzer, article.title, article.abstract) for article in candidates]
    document_frequency = Counter(term for document in (*local_terms, *feed_terms) for term in document)
    count = len(local_terms) + len(feed_terms)
    idf = {term: 1 + log((count + 1) / (frequency + 1)) for term, frequency in document_frequency.items()}

    local_vectors = defaultdict(list)
    for index, terms in enumerate(local_terms):
        for term, weight in unit_vector(terms, idf).items():
            local_vectors[term].append((index, weight))

    results = []
    for article, terms in zip(candidates, feed_terms, strict=True):
        contributions = defaultdict(dict)
        for term, feed_weight in unit_vector(terms, idf).items():
            for index, local_weight in local_vectors.get(term, ()):
                contributions[index][term] = feed_weight * local_weight
        scores = [(index, fsum(matches.values())) for index, matches in contributions.items()]
        scores = sorted((pair for pair in scores if pair[1] >= MIN_SIMILARITY),
                        key=lambda pair: (-pair[1], pair[0]))
        if not scores:
            continue
        best, score = scores[0]
        profile = profiles[best]
        references = [profiles[index] for index, _ in scores if profiles[index]["paper_id"] is not None][:MAX_REFERENCES]
        reason = f"与《{profile['title']}》的标题、摘要或关键词相近。" if profile["paper_id"] else "与手动设置的研究兴趣相近。"
        results.append(asdict(article) | {
            "relevance": round(min(score, 1.0), 4),
            "reason": reason,
            "matched_keywords": matching_keywords(article, profile, contributions[best]),
            "related_papers": [{"paper_id": paper["paper_id"], "title": paper["title"]} for paper in references],
        })
    # Stable sorting preserves the date and URL order for equal scores.
    results.sort(key=lambda item: item["relevance"], reverse=True)
    return results[:ITEM_LIMIT]


class Recommendations:
    def __init__(self, database: Database, analyzer: TermAnalyzer):
        self.database = database
        self.analyzer = analyzer
        self.refresh_lock = Lock()

    def read(self) -> dict:
        with self.database.connect() as connection:
            cached = self.database.recommendation_cache(connection)
            papers = self.database.recommendation_papers(connection)
            settings = self.database.discovery_settings(connection)
            favorites = self.database.discovery_favorites(connection)
        # Earlier versions saved ranked rows with only four article fields.
        articles = [Article(row["title"], url, row["source"], row["published_at"], row.get("abstract", ""),
                            tuple(row.get("authors", ())), tuple(row.get("categories", ())), row.get("feed_url", ""))
                    for row in cached["items"] if (url := web_url(row["url"]))]
        if settings["feeds"] is not None:
            enabled = {feed["url"] for feed in settings["feeds"] if feed["enabled"]}
            articles = [item for item in articles if enabled and (not item.feed_url or item.feed_url in enabled)]
        return self.result(deduplicate(articles), papers, cached["updated_at"], settings["interests"], favorites)

    def result(self, articles: list[Article], papers: list[dict], updated_at: str | None, interests, favorites) -> dict:
        return {"updated_at": updated_at, "mode": "personalized" if papers or interests else "latest",
                "items": rank_articles(articles, papers, self.analyzer, interests),
                "latest_items": [display_article(asdict(article)) for article in latest_articles(articles)[:ITEM_LIMIT]],
                "fetched_count": len(articles), "favorites": [display_article(item) for item in favorites]}

    def settings(self) -> dict:
        with self.database.connect() as connection:
            settings = self.database.discovery_settings(connection)
            papers = self.database.recommendation_papers(connection)
        if settings["feeds"] is None:
            try:
                settings["feeds"] = [asdict(feed) | {"enabled": True} for feed in configured_feeds()]
            except FeedError:
                settings["feeds"] = []
        return settings | {"automatic_interests": inferred_interests(papers, self.analyzer)}

    def favorite(self, url: str, enabled: bool) -> None:
        with self.database.connect(write=True) as connection:
            if enabled:
                items = self.database.recommendation_cache(connection)["items"]
                article = next((item for item in items if item["url"] == url), None)
                if article is None:
                    raise LibraryError("article_not_found", "订阅缓存中找不到这篇论文", 404)
            else:
                article = None
            self.database.save_discovery_favorite(connection, url, article)

    def refresh(self) -> dict:
        with self.refresh_lock:
            with self.database.connect() as connection:
                settings = self.database.discovery_settings(connection)
                previous = self.database.recommendation_cache(connection)
            try:
                feeds = (configured_feeds() if settings["feeds"] is None else
                         [Feed(feed["url"], feed["name"]) for feed in settings["feeds"] if feed["enabled"]])
                if not feeds:
                    return self.read() | {"no_enabled_feeds": True}
                articles = [article for feed in feeds for article in fetch_articles(feed)]
                if not articles:
                    cached = self.read()
                    if cached["updated_at"] is None and tuple(feeds) == DEFAULT_FEEDS:
                        # The announcement feed is intentionally empty on non-announcement days.
                        articles = [replace(article, feed_url=feeds[0].url)
                                    for article in fetch_articles(ARXIV_RECENT) if arxiv_id(article.url)]
                    if not articles:
                        return cached | {"no_new_items": True, "new_count": 0}
            except FeedError as error:
                raise LibraryError("feed_unavailable", str(error), 503) from error

            articles = deduplicate(articles)
            previous_urls = {row["url"] for row in previous["items"]}
            new_count = sum(article.url not in previous_urls for article in articles)
            updated_at = datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
            with self.database.connect(write=True) as connection:
                self.database.save_recommendations(connection, updated_at, [asdict(article) for article in articles])
            return self.read() | {"new_count": new_count}
