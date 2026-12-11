from typing import Annotated

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field, StringConstraints

from paper_search.database import Database
from paper_search.errors import LibraryError
from paper_search.services.recommendations import Recommendations
from paper_search.services.rss import web_url
from paper_search.services.terms import TermAnalyzer, normalize_key

Interest = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
FeedLabel = Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)]


class Subscription(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    name: FeedLabel = ""
    platform: FeedLabel = ""
    channel: FeedLabel = ""
    enabled: bool = True


class DiscoverySettings(BaseModel):
    interests: list[Interest] = Field(max_length=30)
    feeds: list[Subscription] = Field(max_length=16)


class FeedCheck(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    name: FeedLabel = ""
    platform: FeedLabel = ""
    channel: FeedLabel = ""


class Favorite(BaseModel):
    url: str = Field(min_length=1, max_length=4096)
    enabled: bool


def create_recommendations_router(database: Database, analyzer: TermAnalyzer) -> APIRouter:
    router = APIRouter(tags=["recommendations"])
    recommendations = Recommendations(database, analyzer)

    @router.get("/recommendations")
    def read_recommendations():
        return recommendations.read()

    @router.post("/recommendations/fetch")
    def fetch_recommendations():
        return recommendations.fetch()

    @router.post("/recommendations/refresh")
    def refresh_recommendations():
        return recommendations.refresh()

    @router.post("/recommendations/feeds/check")
    def check_feed(proposed: FeedCheck):
        return recommendations.check_feed(proposed.url, proposed.name, proposed.platform, proposed.channel)

    @router.get("/recommendations/settings")
    def settings():
        return recommendations.settings()

    @router.put("/recommendations/settings")
    def update_settings(proposed: DiscoverySettings):
        feeds = {}
        for entry in proposed.feeds:
            url = web_url(entry.url.strip())
            if not url or url in feeds:
                raise LibraryError("invalid_feed", "请输入有效且不重复的 HTTP(S) 订阅地址", 422)
            feeds[url] = {
                "url": url,
                "name": entry.name.strip(),
                "platform": entry.platform.strip(),
                "channel": entry.channel.strip(),
                "enabled": entry.enabled,
            }
        interests = {normalize_key(value): value for value in proposed.interests}
        database.save_discovery_settings({"interests": list(interests.values()), "feeds": list(feeds.values())})
        return recommendations.settings()

    @router.put("/recommendations/favorite", status_code=204, response_class=Response)
    def favorite(change: Favorite):
        url = web_url(change.url)
        if not url:
            raise LibraryError("invalid_article", "原文链接无效", 422)
        recommendations.favorite(url, change.enabled)
        return Response(status_code=204)

    return router
