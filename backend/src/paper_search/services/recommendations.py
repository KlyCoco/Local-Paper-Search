from collections import defaultdict
from datetime import UTC, datetime
from threading import Lock

from paper_search.database import Database
from paper_search.errors import LibraryError
from paper_search.services.rss import Article, FeedError, configured_feeds, fetch_articles
from paper_search.services.terms import normalize_key

ITEM_LIMIT = 20
KeywordIndex = dict[str, dict[int, tuple[str, str]]]


def keyword_index(papers: list[dict]) -> KeywordIndex:
    index = defaultdict(dict)
    for paper in papers:
        for keyword in paper["keywords"]:
            key = normalize_key(keyword)
            if key:
                index[key].setdefault(paper["paper_id"], (paper["title"], keyword.strip()))
    return index


def matching_references(keys: set[str], index: KeywordIndex, allowed_ids: set[int] | None = None) -> dict:
    names, papers = [], {}
    for key in sorted(keys):
        matched_name = None
        for paper_id, (title, name) in index.get(key, {}).items():
            if allowed_ids is None or paper_id in allowed_ids:
                papers[paper_id] = title
                matched_name = matched_name or name
        if matched_name:
            names.append(matched_name)
    return {"matched_keywords": names,
            "related_papers": [{"paper_id": paper_id, "title": papers[paper_id]} for paper_id in sorted(papers)]}


def ranked(items: list[dict]) -> list[dict]:
    items.sort(key=lambda item: item["url"])
    items.sort(key=lambda item: (len(item["matched_keywords"]), item["published_at"] or ""), reverse=True)
    return items[:ITEM_LIMIT]


def recommend(articles: list[Article], index: KeywordIndex) -> list[dict]:
    by_link: dict[str, tuple[Article, set[str]]] = {}
    for article in articles:
        title, summary = normalize_key(article.title), normalize_key(article.summary)
        matches = {key for key in index if key in title or key in summary}
        if not matches:
            continue
        if article.url in by_link:
            previous, keys = by_link[article.url]
            matches |= keys
            if (previous.published_at or "") >= (article.published_at or ""):
                article = previous
        by_link[article.url] = article, matches
    return ranked([
        {"title": article.title, "url": article.url, "source": article.source, "published_at": article.published_at}
        | matching_references(keys, index)
        for article, keys in by_link.values()
    ])


class Recommendations:
    def __init__(self, database: Database):
        self.database = database
        self.refresh_lock = Lock()

    def read(self) -> dict:
        with self.database.connect() as connection:
            result = self.database.recommendation_cache(connection)
            if not result["items"]:
                return result
            index = keyword_index(self.database.recommendation_papers(connection))
        visible = []
        for item in result["items"]:
            references = matching_references({normalize_key(name) for name in item["matched_keywords"]}, index,
                                             {paper["paper_id"] for paper in item["related_papers"]})
            if references["related_papers"]:
                visible.append(item | references)
        return {"updated_at": result["updated_at"], "items": ranked(visible)}

    def refresh(self) -> dict:
        with self.refresh_lock:
            try:
                articles = [article for feed in configured_feeds() for article in fetch_articles(feed)]
            except FeedError as error:
                raise LibraryError("feed_unavailable", str(error), 503) from error
            with self.database.connect(write=True) as connection:
                items = recommend(articles, keyword_index(self.database.recommendation_papers(connection)))
                updated_at = datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
                self.database.save_recommendations(connection, updated_at, items)
            return {"updated_at": updated_at, "items": items}
