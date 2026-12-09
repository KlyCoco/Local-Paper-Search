"""Generate the center's adjacency list from whole keyword values."""

from collections import defaultdict

from .index import SearchIndex
from .terms import normalize_key


def related_papers(index: SearchIndex, paper_id: int, limit: int = 10) -> dict | None:
    center = index.documents.get(paper_id)
    if center is None:
        return None

    keywords = {}
    for keyword in center.keywords:
        key = normalize_key(keyword)
        if key:
            keywords.setdefault(key, keyword)

    neighbors = defaultdict(list)
    for key, display in keywords.items():
        for neighbor in index.keywords[key]:
            if neighbor != paper_id:
                neighbors[neighbor].append(display)

    ordered = sorted(neighbors, key=lambda neighbor: (-len(neighbors[neighbor]), neighbor))[:limit]
    return {
        "nodes": [
            {"paper_id": node, "title": index.documents[node].title}
            for node in (paper_id, *ordered)
        ],
        "edges": [
            {"source": paper_id, "target": node, "weight": len(neighbors[node]), "shared_keywords": neighbors[node]}
            for node in ordered
        ],
        "center_keywords": list(keywords.values()),
    }
