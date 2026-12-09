import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from xml.etree.ElementTree import Element, ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring


class FeedError(Exception):
    pass


@dataclass(frozen=True)
class Feed:
    url: str
    name: str = ""


@dataclass(frozen=True)
class Article:
    title: str
    url: str
    source: str
    published_at: str | None
    summary: str


def web_url(value: str) -> str | None:
    try:
        parts = urlsplit(value)
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username is not None:
            return None
        port = parts.port
    except ValueError:
        return None
    if any(character.isspace() or ord(character) < 32 for character in value):
        return None
    host = parts.hostname.lower()
    host = f"[{host}]" if ":" in host else host
    default_port = 80 if parts.scheme == "http" else 443
    netloc = host if port in (None, default_port) else f"{host}:{port}"
    return urlunsplit((parts.scheme, netloc, parts.path or "/", parts.query, ""))


def configured_feeds() -> list[Feed]:
    path = os.environ.get("PAPER_SEARCH_RSS_FEEDS")
    if not path:
        raise FeedError("尚未配置 RSS 订阅源")
    try:
        entries = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise FeedError("无法读取 RSS 订阅配置") from error
    if not isinstance(entries, list) or not entries:
        raise FeedError("RSS 配置须为非空的订阅源数组")
    feeds = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise FeedError("RSS 配置中的每个订阅源须为对象")
        url = entry.get("url")
        name = entry.get("name", "")
        if not isinstance(url, str) or not web_url(url.strip()) or not isinstance(name, str):
            raise FeedError("RSS 订阅源须提供有效的 HTTP(S) 地址及可选名称")
        feeds.append(Feed(url.strip(), name.strip()))
    return feeds


class FeedText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = None

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden = tag

    def handle_endtag(self, tag):
        if self.hidden == tag:
            self.hidden = None

    def handle_data(self, data):
        if self.hidden is None:
            self.parts.append(data.strip())


def field(element: Element, *names: str) -> str:
    for name in names:
        child = next((child for child in element if child.tag.rsplit("}", 1)[-1] == name), None)
        if child is not None:
            text = " ".join(child.itertext()).strip()
            if text:
                return text
    return ""


def plain_text(html: str) -> str:
    parser = FeedText()
    parser.feed(html)
    parser.close()
    return " ".join(" ".join(parser.parts).split())


def publication_date(value: str) -> str | None:
    if not value:
        return None
    try:
        try:
            date = parsedate_to_datetime(value)
        except ValueError:
            date = datetime.fromisoformat(value)
        date = date.replace(tzinfo=UTC) if date.tzinfo is None else date.astimezone(UTC)
        return date.isoformat(timespec="seconds").replace("+00:00", "Z")
    except (ValueError, OverflowError):
        return None


def fetch_articles(feed: Feed) -> list[Article]:
    limit = 5 * 1024 * 1024
    try:
        request = Request(feed.url, headers={"User-Agent": "Local-Paper-Search/1.0", "Accept": "application/rss+xml, application/xml, text/xml"})
        with urlopen(request, timeout=8) as response:
            content = response.read(limit + 1)
            base_url = response.geturl()
        if len(content) > limit:
            raise FeedError("RSS 响应超过 5 MiB")
        root = fromstring(content, forbid_dtd=True)
        channel = root.find("channel") if root.tag == "rss" else None
        if channel is None:
            raise FeedError("响应不是 RSS 订阅文档")
        source = feed.name or plain_text(field(channel, "title")) or urlsplit(feed.url).hostname
        articles = []
        for item in channel.findall("item"):
            title = plain_text(field(item, "title"))
            try:
                link = field(item, "link")
                url = web_url(urljoin(base_url, link)) if link else None
            except ValueError:
                url = None
            if not title or not url:
                continue
            articles.append(Article(title, url, source, publication_date(field(item, "pubDate", "date")),
                                    plain_text(field(item, "description", "encoded"))))
        return articles
    except (OSError, HTTPException, ParseError, DefusedXmlException, ValueError) as error:
        raise FeedError("RSS 订阅源连接或解析失败") from error
