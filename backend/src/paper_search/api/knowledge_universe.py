"""Read-only keyword coverage and co-occurrence for the knowledge universe."""

import json
from collections import Counter, defaultdict
from itertools import combinations
from threading import Lock
from typing import Annotated

from fastapi import APIRouter, Query

from paper_search.database import Database
from paper_search.errors import LibraryError
from paper_search.services.terms import keyword_labels, normalize_keyword_key


class UniverseSnapshot:
    def __init__(self, rows):
        self.papers = {}
        self.paper_keywords = {}
        self.postings = defaultdict(list)
        spellings = defaultdict(Counter)
        for row in rows:
            paper_id = str(row["paper_id"])
            labels = keyword_labels(json.loads(row["keywords"]))
            self.papers[paper_id] = {"paper_id": paper_id, "title": row["title"], "year": row["year"]}
            self.paper_keywords[paper_id] = tuple(sorted(labels))
            for key, label in labels.items():
                self.postings[key].append(paper_id)
                spellings[key][label.strip()] += 1

        self.nodes = {
            key: {
                "id": key,
                "label": min(labels, key=lambda label: (-labels[label], label)),
                "count": len(self.postings[key]),
            }
            for key, labels in spellings.items()
        }
        self.ranked = sorted(self.nodes, key=lambda key: (-self.nodes[key]["count"], key))

    def strength(self, left, right, count):
        return count / (self.nodes[left]["count"] + self.nodes[right]["count"] - count)

    def graph(self, limit, focus):
        visible = self.ranked[:limit]
        if focus in self.nodes:
            related = [item["id"] for item in self.neighbors(focus)[:16]]
            priority = dict.fromkeys([focus, *related, *visible])
            visible = sorted(list(priority)[:limit], key=lambda key: (-self.nodes[key]["count"], key))
        selected = set(visible)
        counts = Counter(
            edge
            for keys in self.paper_keywords.values()
            for edge in combinations((key for key in keys if key in selected), 2)
        )
        links = [
            {"source": left, "target": right, "count": count, "strength": self.strength(left, right, count)}
            for (left, right), count in counts.items()
        ]
        links.sort(key=lambda link: (
            focus not in (link["source"], link["target"]),
            -link["count"], -link["strength"], link["source"], link["target"],
        ))
        return {
            "paper_count": len(self.papers),
            "keyword_count": len(self.nodes),
            "core_frequency": self.nodes[self.ranked[0]]["count"] if self.ranked else 0,
            "nodes": [self.nodes[key] for key in visible],
            "links": links[:600],
            "link_count": len(links),
        }

    def search(self, query):
        key = normalize_keyword_key(query)
        if not key:
            return []
        exact = [self.nodes[key]] if key in self.nodes else []
        return (exact + [
            self.nodes[item] for item in self.ranked
            if item != key and (key in item or key in normalize_keyword_key(self.nodes[item]["label"]))
        ])[:12]

    def neighbors(self, key):
        counts = Counter(
            other for paper_id in self.postings.get(key, ()) for other in self.paper_keywords[paper_id]
            if other != key
        )
        neighbors = [
            self.nodes[other] | {"cooccurrences": count, "strength": self.strength(key, other, count)}
            for other, count in counts.items()
        ]
        return sorted(neighbors, key=lambda item: (-item["cooccurrences"], -item["strength"], item["id"]))

    def detail(self, key, page, page_size):
        if key not in self.nodes:
            raise LibraryError("universe_keyword_not_found", "该关键词已不在馆藏中", 404)
        ids = self.postings[key]
        offset = (page - 1) * page_size
        neighbors = self.neighbors(key)
        return {
            "node": self.nodes[key],
            "neighbors": neighbors[:40],
            "neighbor_count": len(neighbors),
            "papers": [self.papers[paper_id] for paper_id in ids[offset:offset + page_size]],
            "page": page,
            "page_size": page_size,
        }


def create_knowledge_universe_router(database: Database) -> APIRouter:
    router = APIRouter(prefix="/knowledge-universe", tags=["knowledge-universe"])
    lock = Lock()
    cached_revision = None
    cached_snapshot = None

    def snapshot():
        nonlocal cached_revision, cached_snapshot
        with lock:
            revision = database.search_revision()
            if revision != cached_revision:
                with database.connect() as connection:
                    rows = connection.execute(
                        "SELECT paper_id, title, year, keywords FROM papers "
                        "WHERE deleted_at IS NULL ORDER BY paper_id DESC"
                    ).fetchall()
                cached_snapshot = UniverseSnapshot(rows)
                cached_revision = revision
            return f"{revision[0]}:{revision[1]}", cached_snapshot

    @router.get("")
    def graph(limit: Annotated[int, Query(ge=10, le=200)] = 120, focus: str = ""):
        revision, data = snapshot()
        return {"revision": revision, **data.graph(limit, focus)}

    @router.get("/keywords")
    def search(q: Annotated[str, Query(min_length=1, max_length=200)]):
        _, data = snapshot()
        return {"items": data.search(q)}

    @router.get("/keyword")
    def detail(keyword: Annotated[str, Query(min_length=1)], page: Annotated[int, Query(ge=1)] = 1,
               page_size: Annotated[int, Query(ge=1, le=50)] = 12):
        _, data = snapshot()
        return data.detail(keyword, page, page_size)

    return router

