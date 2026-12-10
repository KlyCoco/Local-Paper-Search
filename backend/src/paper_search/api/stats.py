import csv
import io
from collections import Counter, defaultdict

from fastapi import APIRouter, Response

from paper_search.database import Database
from paper_search.services.terms import keyword_labels


def create_stats_router(database: Database) -> APIRouter:
    router = APIRouter()

    @router.get("/stats")
    def stats():
        metadata, types = database.stats_metadata()
        spellings = defaultdict(Counter)
        for paper in metadata:
            for key, label in keyword_labels(paper.keywords).items():
                spellings[key][label.strip()] += 1
        keywords = {min(labels, key=lambda label: (-labels[label], label)): sum(labels.values())
                    for labels in spellings.values()}
        authors = Counter(author for paper in metadata for author in set(paper.authors))
        years = Counter(paper.year for paper in metadata if paper.year is not None)
        return {
            "total": len(metadata),
            "file_types": [{"type": kind, "count": count} for kind, count in sorted(Counter(types).items())],
            "hot_keywords": [{"keyword": label, "count": count}
                             for label, count in sorted(keywords.items(), key=lambda item: (-item[1], item[0]))],
            "authors": [{"author": label, "count": count}
                        for label, count in sorted(authors.items(), key=lambda item: (-item[1], item[0]))],
            "yearly": [{"year": year, "count": count} for year, count in sorted(years.items())],
        }

    @router.get("/stats/export")
    def export_stats():
        snapshot = stats()
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(("metric", "label", "count"))
        for metric, field in (("hot_keywords", "keyword"), ("authors", "author"), ("yearly", "year")):
            writer.writerows((metric, row[field], row["count"]) for row in snapshot[metric])
        return Response(output.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="stats.csv"'})

    return router
