import json
import os
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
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
    platform: str = ""
    channel: str = ""


DEFAULT_FEEDS = (
    Feed("https://rss.arxiv.org/rss/cs.IR", "arXiv cs.IR", "arXiv", "cs.IR 信息检索"),
    Feed("https://rss.arxiv.org/rss/cs.CL", "arXiv cs.CL", "arXiv", "cs.CL 计算语言学"),
    Feed("https://rss.arxiv.org/rss/cs.LG", "arXiv cs.LG", "arXiv", "cs.LG 机器学习"),
    Feed("https://rss.arxiv.org/rss/stat.ML", "arXiv stat.ML", "arXiv", "stat.ML 统计学习"),
)
ARXIV_RECENT = Feed(
    "https://export.arxiv.org/api/query?search_query=cat%3Acs.IR%20OR%20cat%3Acs.CL%20OR%20cat%3Acs.LG%20OR%20cat%3Astat.ML"
    "&sortBy=submittedDate&sortOrder=descending&max_results=25", "arXiv 最近提交", "arXiv", "最近提交",
)
TIMEOUT = 8
MAX_BYTES = 5 * 1024 * 1024
ARXIV_ID = re.compile(r"(?:\d{4}\.\d{4,5}|[a-z.-]+/\d{7})(?:v\d+)?", re.IGNORECASE)


@dataclass(frozen=True)
class Article:
    title: str
    url: str
    source: str
    published_at: str | None
    abstract: str = ""
    authors: tuple[str, ...] = ()
    categories: tuple[str, ...] = ()
    feed_url: str = ""
    channel: str = ""
    stable_id: str = ""
    revision: int = 0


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
        return list(DEFAULT_FEEDS)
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
        platform = entry.get("platform", "")
        channel = entry.get("channel", "")
        if (not isinstance(url, str) or not web_url(url.strip())
                or not all(isinstance(value, str) for value in (name, platform, channel))):
            raise FeedError("RSS 订阅源须提供有效的 HTTP(S) 地址及可选名称")
        feeds.append(Feed(url.strip(), name.strip(), platform.strip(), channel.strip()))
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
        for child in children(element, name):
            text = " ".join(child.itertext()).strip()
            if text:
                return text
    return ""


def children(element: Element, name: str) -> list[Element]:
    return [child for child in element if child.tag.rsplit("}", 1)[-1] == name]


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


def article_url(item: Element, base_url: str) -> str | None:
    for link in children(item, "link"):
        value = (link.text or "").strip() or link.get("href", "").strip()
        if value and link.get("rel", "alternate") == "alternate":
            try:
                url = web_url(urljoin(base_url, value))
            except ValueError:
                continue
            if url:
                return url
    return None


def arxiv_id(url: str) -> str | None:
    parts = urlsplit(url)
    if parts.hostname not in {"arxiv.org", "www.arxiv.org", "export.arxiv.org"}:
        return None
    section, _, identifier = parts.path.lstrip("/").partition("/")
    identifier = identifier.removesuffix(".pdf")
    if section in {"abs", "pdf"} and ARXIV_ID.fullmatch(identifier):
        return re.sub(r"v\d+$", "", identifier, flags=re.IGNORECASE).lower()
    return None


def parse_articles(content: bytes, feed: Feed, base_url: str) -> list[Article]:
    root = fromstring(content, forbid_dtd=True)
    kind = root.tag.rsplit("}", 1)[-1]
    if kind == "rss" and (channels := children(root, "channel")):
        channel = channels[0]
        entries = children(channel, "item")
    elif kind == "feed":
        channel = root
        entries = children(channel, "entry")
    else:
        raise FeedError("响应不是 RSS 或 Atom 订阅文档")
    source = feed.platform or feed.name or plain_text(field(channel, "title")) or urlsplit(feed.url).hostname
    feed_channel = feed.channel or (feed.name if feed.platform else "")
    articles = []
    for entry in entries:
        url = article_url(entry, base_url)
        identifier = arxiv_id(url) if url else None
        title = field(entry, "title")
        title = " ".join(title.split()) if identifier else plain_text(title)
        if not url or not title:
            continue
        summary = field(entry, "summary", "description", "encoded", "content")
        creator = field(entry, "creator")
        if kind == "rss" and identifier:
            summary = re.sub(r"^arXiv:\S+\s+Announce Type:\s*[^\s]+\s+Abstract:\s*", "", summary)
            abstract = " ".join(summary.split())
        else:
            abstract = plain_text(summary)
        authors = [field(author, "name") or " ".join(author.itertext()).strip()
                   for author in children(entry, "author")]
        if creator:
            authors.extend(re.split(r"[,;]", creator))
        categories = (category.get("term") or category.text or "" for category in children(entry, "category"))
        revision = re.search(r"v(\d{1,8})(?:\.pdf)?$", urlsplit(url).path, re.I) if identifier else None
        parts = urlsplit(url)
        doi = (parts.path.lstrip("/") if parts.hostname in {"doi.org", "dx.doi.org"} else field(entry, "doi"))
        stable_id = ""
        if doi and re.fullmatch(r"10\.\d{4,9}/\S+", doi, re.I):
            stable_id = "doi:" + doi.casefold()
        elif entry_id := field(entry, "guid", "id"):
            stable_id = "feed:" + feed.url + "#" + entry_id
        articles.append(Article(
            title, url, source, publication_date(field(entry, "pubDate", "published", "date", "updated")), abstract,
            tuple(dict.fromkeys(author.strip() for author in authors if author.strip())),
            tuple(dict.fromkeys(category.strip() for category in categories if category.strip())),
            feed.url, feed_channel, stable_id, int(revision[1]) if revision else 0,
        ))
    if entries and not articles:
        raise FeedError("订阅中没有带有效标题和链接的条目")
    return articles


def fetch_articles(feed: Feed) -> list[Article]:
    source = feed.name or urlsplit(feed.url).hostname
    try:
        request = Request(feed.url, headers={"User-Agent": "Local-Paper-Search/1.0",
                                            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml"})
        # urllib uses HTTP(S)_PROXY/NO_PROXY and the Windows system proxy when applicable.
        with urlopen(request, timeout=TIMEOUT) as response:
            content = response.read(MAX_BYTES + 1)
            base_url = response.geturl()
        if len(content) > MAX_BYTES:
            raise FeedError("RSS 响应超过 5 MiB")
        return parse_articles(content, feed, base_url)
    except HTTPError as error:
        error.close()
        raise FeedError(f"{source} 订阅源返回 HTTP {error.code}") from error
    except (TimeoutError, URLError) as error:
        if isinstance(getattr(error, "reason", error), TimeoutError):
            raise FeedError(f"{source} 订阅源请求超时") from error
        raise FeedError(f"{source} 订阅源连接失败，请检查网络或代理") from error
    except (OSError, HTTPException) as error:
        raise FeedError(f"{source} 订阅源连接中断") from error
    except (ParseError, DefusedXmlException, ValueError, LookupError) as error:
        raise FeedError(f"{source} 订阅源解析失败") from error
    except FeedError as error:
        raise FeedError(f"{source}：{error}") from error
