import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from datetime import UTC, datetime
from math import fsum, log, sqrt
from threading import Lock
from urllib.parse import urlsplit

from paper_search.database import Database
from paper_search.errors import LibraryError
from paper_search.services.index import FIELD_WEIGHTS
from paper_search.services.rss import (
    ARXIV_RECENT,
    DEFAULT_FEEDS,
    Article,
    Feed,
    FeedError,
    arxiv_id,
    configured_feeds,
    fetch_articles,
    web_url,
)
from paper_search.services.terms import STOP_WORDS, TermAnalyzer, normalize_key

ITEM_LIMIT = 20
MIN_SIMILARITY = 0.08
MAX_REFERENCES = 3
MAX_MATCHES = 5
MAX_EVIDENCE_TERMS = 5
MAX_FEED_WORKERS = 4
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


def article_identity(url: str, stable_id: str = "") -> str:
    if identifier := arxiv_id(url):
        return f"https://arxiv.org/abs/{identifier}"
    return stable_id or url


def article_from_row(row: dict) -> Article | None:
    url = web_url(str(row.get("url") or ""))
    if not url:
        return None
    return Article(
        str(row.get("title") or ""),
        url,
        str(row.get("source") or ""),
        row.get("published_at"),
        str(row.get("abstract") or ""),
        tuple(str(author) for author in (row.get("authors") or ())),
        tuple(str(category) for category in (row.get("categories") or ())),
        str(row.get("feed_url") or ""),
        str(row.get("channel") or ""),
        str(row.get("stable_id") or ""),
        int(row.get("revision") or 0),
    )


def cache_articles(cached: dict) -> list[Article]:
    return [article for row in cached["items"] if (article := article_from_row(row))]


def deduplicate(articles: list[Article]) -> list[Article]:
    distinct = {}
    url_keys = {}
    for article in articles:
        identifier = arxiv_id(article.url)
        key = article_identity(article.url, article.stable_id)
        if identifier:
            article = replace(article, url=key)
        key = key if key in distinct else url_keys.get(article.url, key)
        url_keys[article.url] = key
        previous = distinct.get(key)
        if previous is not None:
            if (previous.revision, previous.published_at or "") > (article.revision, article.published_at or ""):
                article, previous = previous, article
            article = replace(
                article,
                abstract=article.abstract or previous.abstract,
                authors=article.authors or previous.authors,
                categories=tuple(dict.fromkeys(article.categories + previous.categories)),
                source=article.source or previous.source,
                feed_url=article.feed_url or previous.feed_url,
                channel=article.channel or previous.channel,
                stable_id=article.stable_id or previous.stable_id,
            )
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


def literal_matches(article: Article, keywords) -> list[str]:
    text = normalize_key(f"{article.title} {article.abstract}")
    matches = []
    for keyword in keywords:
        term = normalize_key(keyword)
        if len(term) < 2:
            continue
        # Preserve Chinese phrase matches and require word boundaries on ASCII ends.
        left = r"(?<![a-z0-9])" if term[0].isascii() and term[0].isalnum() else ""
        right = r"(?![a-z0-9])" if term[-1].isascii() and term[-1].isalnum() else ""
        if re.search(left + re.escape(term) + right, text):
            matches.append(keyword)
    return matches


def matching_keywords(article: Article, paper: dict, contributions: dict[str, float]) -> list[str]:
    phrases = literal_matches(article, paper.get("keywords") or ())
    terms = sorted(contributions, key=lambda term: (-contributions[term], term))
    return (phrases + [term for term in terms if term not in phrases])[:MAX_MATCHES]


def evidence_terms(contributions: dict[str, float]) -> list[dict]:
    ordered = sorted(contributions, key=lambda term: (-contributions[term], term))
    return [{"term": term, "weight": round(contributions[term], 4)} for term in ordered[:MAX_EVIDENCE_TERMS]]


def latest_articles(articles: list[Article]) -> list[Article]:
    latest = sorted(articles, key=lambda article: article.url)
    latest.sort(key=lambda article: article.published_at or "", reverse=True)
    return latest


def display_article(article: dict) -> dict:
    return article | {
        "relevance": None, "reason": "", "matched_keywords": [], "related_papers": [],
        "related_evidence": [], "match_source": "latest", "evidence": None,
    }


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
        related = [profiles[index] for index, _ in scores if profiles[index]["paper_id"] is not None]
        references = related[:MAX_REFERENCES]
        reference_evidence = [
            {
                "paper_id": profiles[index]["paper_id"],
                "title": profiles[index]["title"],
                "relevance": round(value, 4),
                "matched_keywords": matching_keywords(article, profiles[index], contributions[index]),
            }
            for index, value in scores
            if profiles[index]["paper_id"] is not None
        ][:MAX_REFERENCES]
        is_interest = profile["paper_id"] is None
        matched = matching_keywords(article, profile, contributions[best])
        if is_interest:
            interests_hit = literal_matches(article, profile["keywords"])
            reason = f"命中你手动设置的研究兴趣：{'、'.join(interests_hit[:3]) or '、'.join(matched[:3])}。"
        else:
            reason = (f"与本地文献《{profile['title']}》在标题、摘要或关键词上重合 "
                      f"{len(contributions[best])} 个文本特征。")
        results.append(asdict(article) | {
            "relevance": round(min(score, 1.0), 4),
            "reason": reason,
            "match_source": "interest" if is_interest else "local_paper",
            "matched_keywords": matched,
            "related_papers": [{"paper_id": paper["paper_id"], "title": paper["title"]} for paper in references],
            "related_evidence": reference_evidence,
            "evidence": {
                "match_source": "interest" if is_interest else "local_paper",
                "profile_title": profile["title"],
                "interest_terms": list(profile["keywords"]) if is_interest else [],
                "shared_term_count": len(contributions[best]),
                "terms": evidence_terms(contributions[best]),
            },
        })
    # Stable sorting preserves the date and URL order for equal scores.
    results.sort(key=lambda item: item["relevance"], reverse=True)
    return results[:ITEM_LIMIT]


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def feed_platform(feed: dict) -> str:
    host = urlsplit(feed.get("url") or "").hostname or feed.get("url") or "订阅源"
    if host.endswith("arxiv.org"):
        return "arXiv"
    return str(feed.get("platform") or feed.get("name") or host)


def feed_channel(feed: dict) -> str:
    channel = str(feed.get("channel") or "").strip()
    if channel:
        return channel
    host = urlsplit(feed.get("url") or "").hostname or feed.get("url") or "综合"
    return str(feed.get("name") or host)


def feed_entries(settings: dict) -> list[dict]:
    if settings.get("feeds") is not None:
        return [
            {
                "url": entry.get("url", ""),
                "name": entry.get("name", ""),
                "platform": feed_platform(entry),
                "channel": feed_channel(entry),
                "enabled": bool(entry.get("enabled", True)),
            }
            for entry in settings["feeds"]
            if entry.get("url")
        ]
    try:
        return [asdict(feed) | {"enabled": True} for feed in configured_feeds()]
    except FeedError:
        return []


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
            last_fetch = self.database.recommendation_fetch_state(connection)
        feeds = feed_entries(settings)
        articles = cache_articles(cached)
        if settings.get("feeds") is not None:
            enabled = {feed["url"] for feed in feeds if feed["enabled"]}
            # Earlier caches may lack feed_url; keep those rows visible.
            articles = [item for item in articles if not item.feed_url or item.feed_url in enabled]
        articles = deduplicate(articles)
        counts = Counter(article.feed_url for article in articles)
        feed_rows = [feed | {"count": counts.get(feed["url"], 0)} for feed in feeds]
        return self.result(articles, papers, cached["updated_at"], settings["interests"], favorites) | {
            "candidate_count": len(articles),
            "feed_counts": dict(counts),
            "feeds": feed_rows,
            "feed_summary": {
                "platforms": len({feed_platform(feed) for feed in feed_rows}),
                "channels": len(feed_rows),
                "enabled_channels": sum(1 for feed in feed_rows if feed["enabled"]),
            },
            "last_fetch": last_fetch,
        }

    def result(self, articles: list[Article], papers: list[dict], updated_at: str | None, interests, favorites) -> dict:
        return {"updated_at": updated_at, "mode": "personalized" if papers or interests else "latest",
                "items": rank_articles(articles, papers, self.analyzer, interests),
                "latest_items": [display_article(asdict(article)) for article in latest_articles(articles)[:ITEM_LIMIT]],
                "fetched_count": len(articles), "favorites": [display_article(item) for item in favorites]}

    def settings(self) -> dict:
        with self.database.connect() as connection:
            settings = self.database.discovery_settings(connection)
            papers = self.database.recommendation_papers(connection)
        feeds = feed_entries(settings)
        return settings | {
            "feeds": feeds,
            "automatic_interests": inferred_interests(papers, self.analyzer),
            "local_paper_count": len(papers),
            "feed_summary": {
                "platforms": len({feed_platform(feed) for feed in feeds}),
                "channels": len(feeds),
                "enabled_channels": sum(1 for feed in feeds if feed["enabled"]),
            },
        }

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

    @staticmethod
    def fetch_feed(feed: Feed) -> tuple[Feed, list[Article], str]:
        try:
            return feed, fetch_articles(feed), ""
        except FeedError as error:
            return feed, [], str(error)
        except Exception:  # noqa: BLE001 - keep one broken feed from aborting the whole refresh.
            return feed, [], "订阅源获取失败"

    def fetch(self) -> dict:
        with self.refresh_lock:
            with self.database.connect() as connection:
                settings = self.database.discovery_settings(connection)
                previous = self.database.recommendation_cache(connection)
                previous_items = deduplicate(cache_articles(previous))
                all_feeds = feed_entries(settings)
            feeds = [Feed(feed["url"], feed["name"], feed["platform"], feed["channel"])
                     for feed in all_feeds if feed["enabled"]]
            enabled_urls = {feed.url for feed in feeds}
            previous_active = [article for article in previous_items if article.feed_url in enabled_urls]
            attempted_at = now_iso()
            summary = {
                "attempted_at": attempted_at,
                "updated_at": previous["updated_at"],
                "new_count": 0,
                "candidate_count": len(previous_active),
                "feed_total": len(feeds),
                "feed_ok": 0,
                "feed_failed": 0,
                "feeds": [],
                "error": "",
                "from_cache": False,
            }
            if not feeds:
                summary["status"] = "no_feeds"
                summary["from_cache"] = bool(previous["updated_at"])
                with self.database.connect(write=True) as connection:
                    self.database.save_recommendation_fetch_state(connection, summary)
                return summary

            with ThreadPoolExecutor(max_workers=min(MAX_FEED_WORKERS, len(feeds))) as executor:
                outcomes = list(executor.map(self.fetch_feed, feeds))
            fetched = []
            statuses = []
            for feed, articles, error in outcomes:
                statuses.append({
                    "url": feed.url, "name": feed.name, "platform": feed.platform,
                    "channel": feed.channel, "ok": not error, "count": len(articles),
                    "error": error,
                })
                if error:
                    summary["feed_failed"] += 1
                else:
                    summary["feed_ok"] += 1
                    fetched.extend(articles)
            summary["feeds"] = statuses
            if not summary["feed_ok"]:
                summary["status"] = "failed"
                summary["error"] = "；".join(status["error"] for status in statuses if status["error"])
                summary["from_cache"] = bool(previous["updated_at"])
                with self.database.connect(write=True) as connection:
                    self.database.save_recommendation_fetch_state(connection, summary)
                return summary

            fetched = deduplicate(fetched)
            if not fetched and not previous_items and {feed.url for feed in feeds} == {feed.url for feed in DEFAULT_FEEDS}:
                try:
                    recent = fetch_articles(ARXIV_RECENT)
                except FeedError:
                    recent = []
                fetched = deduplicate([
                    replace(article, source=feeds[0].platform or article.source,
                            feed_url=feeds[0].url, channel=feeds[0].channel)
                    for article in recent if arxiv_id(article.url)
                ])
            # Include normalized URLs for caches written before feed IDs were recorded.
            previous_url_keys = {article_identity(article.url) for article in previous_items}
            previous_keys = previous_url_keys | {
                article_identity(article.url, article.stable_id) for article in previous_items
            }
            fetched_keys = {article_identity(article.url, article.stable_id) for article in fetched}
            new_count = sum(
                article_identity(article.url, article.stable_id) not in previous_keys
                and article.url not in previous_url_keys
                for article in fetched
            )
            # Prefer the copy returned by an enabled feed so a paper cross-listed in a
            # disabled channel does not disappear while another enabled feed still serves it.
            retained = [
                article for article in previous_items
                if article_identity(article.url, article.stable_id) not in fetched_keys
                and article.url not in fetched_keys
            ]
            merged = deduplicate([*retained, *fetched])
            active_count = sum(1 for article in merged if article.feed_url in enabled_urls)
            updated_at = now_iso()
            summary.update({
                "status": "partial" if summary["feed_failed"] else "success",
                "updated_at": updated_at,
                "new_count": new_count,
                "candidate_count": active_count,
                "error": "；".join(status["error"] for status in statuses if status["error"]),
            })
            with self.database.connect(write=True) as connection:
                self.database.save_recommendations(
                    connection, updated_at, [asdict(article) for article in merged],
                )
                self.database.save_recommendation_fetch_state(connection, summary)
            return summary

    def refresh(self) -> dict:
        summary = self.fetch()
        if summary["status"] == "failed":
            raise LibraryError("feed_unavailable", summary["error"] or "订阅源获取失败", 503)
        payload = self.read() | {"new_count": summary["new_count"]}
        if summary["status"] == "no_feeds":
            payload["no_enabled_feeds"] = True
        elif summary["new_count"] == 0:
            payload["no_new_items"] = True
        return payload

    def check_feed(self, url: str, name: str = "", platform: str = "", channel: str = "") -> dict:
        normalized = web_url(url.strip())
        if not normalized:
            raise LibraryError("invalid_feed", "请输入有效的 HTTP(S) 订阅地址", 422)
        feed = Feed(normalized, name.strip(), platform.strip(), channel.strip())
        try:
            articles = fetch_articles(feed)
        except FeedError as error:
            raise LibraryError("feed_unavailable", str(error), 422) from error
        parts = urlsplit(normalized)
        host = parts.hostname or ""
        if host.endswith("arxiv.org"):
            suggested_platform = "arXiv"
            path = parts.path.strip("/")
            suggested_channel = path[4:] if path.startswith("rss/") else (feed.channel or feed.name or "arXiv")
        else:
            suggested_platform = feed.platform or (articles[0].source if articles else host)
            suggested_channel = feed.channel or feed.name or (articles[0].source if articles else host)
        return {
            "ok": True,
            "article_count": len(articles),
            "sample_titles": [article.title for article in articles[:3]],
            "feed": {
                "url": normalized,
                "name": feed.name or suggested_channel,
                "platform": suggested_platform[:80],
                "channel": suggested_channel[:80],
            },
        }
