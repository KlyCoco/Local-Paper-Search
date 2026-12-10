import csv
import io
from collections import Counter, defaultdict
from itertools import combinations

from fastapi import APIRouter, Response

from paper_search.database import Database


def keyword_network(paper_keywords: list[set[str]], hot_keywords: list[dict]) -> dict:
    candidates = {row["keyword"] for row in hot_keywords[:24]}
    pairs = Counter(
        pair for keywords in paper_keywords
        for pair in combinations(sorted(keywords & candidates), 2)
    )
    strongest = sorted(pairs.items(), key=lambda item: (-item[1], item[0]))[:60]
    active = {keyword for pair, _ in strongest for keyword in pair}
    return {
        "nodes": [row for row in hot_keywords[:24] if row["keyword"] in active],
        "links": [{"source": source, "target": target, "count": count}
                  for (source, target), count in strongest],
    }


def topic_trend(years: Counter, dated_keywords: list[tuple[int, set[str]]]) -> dict:
    ordered = sorted(years)
    if len(ordered) < 4:
        return {"reason": "至少需要 4 个有发表年份的年份组。"}
    split = ordered[len(ordered) // 2]
    sizes = [sum(count for year, count in years.items() if (year >= split) == recent) for recent in (False, True)]
    if min(sizes) < 10:
        return {"reason": "较早和较近两个时段各需至少 10 篇有发表年份的文献。"}
    before = Counter(word for year, words in dated_keywords if year < split for word in words)
    after = Counter(word for year, words in dated_keywords if year >= split for word in words)
    changes = {word: count / sizes[1] - before[word] / sizes[0]
               for word, count in after.items() if count >= 3}
    if not changes or max(changes.values()) < 0.10:
        return {"reason": "暂无增加至少 10 个百分点且近段覆盖至少 3 篇的关键词。"}
    keyword = min(changes, key=lambda word: (-changes[word], word))
    return {"keyword": keyword, "before": {"start": ordered[0], "end": max(year for year in ordered if year < split),
                                           "count": before[keyword], "total": sizes[0]},
            "after": {"start": split, "end": ordered[-1], "count": after[keyword], "total": sizes[1]}}


def create_stats_router(database: Database) -> APIRouter:
    router = APIRouter()

    def snapshot(include_network: bool = False) -> dict:
        metadata = database.stats_metadata()
        spellings, sources = defaultdict(Counter), defaultdict(Counter)
        for _, _, _, _, origin, terms in metadata:
            for key, label in terms.items():
                spellings[key][label.strip()] += 1
                sources[key][origin] += 1
        labels = {key: min(counts, key=lambda label: (-counts[label], label))
                  for key, counts in spellings.items()}
        paper_keywords = [{labels[key] for key in terms} for *_, terms in metadata]
        hot_keywords = sorted([
            {"keyword": label, "count": sum(sources[key].values())}
            for key, label in labels.items()
        ], key=lambda row: (-row["count"], row["keyword"]))
        authors = Counter(author for _, names, *_ in metadata for author in names)
        years = Counter(year for year, *_ in metadata if year is not None)
        types = Counter(kind for _, _, kind, *_ in metadata)
        result = {
            "total": len(metadata),
            "file_types": [{"type": kind, "count": count} for kind, count in sorted(types.items())],
            "hot_keywords": hot_keywords,
            "authors": [{"author": label, "count": count}
                        for label, count in sorted(authors.items(), key=lambda item: (-item[1], item[0]))],
            "yearly": [{"year": year, "count": count} for year, count in sorted(years.items())],
        }
        if include_network:
            intake_years = Counter(int(year) for _, _, _, year, *_ in metadata if year is not None)
            result["keyword_sources"] = {label: dict(sources[key]) for key, label in labels.items()}
            result["intake_yearly"] = [{"year": year, "count": count} for year, count in sorted(intake_years.items())]
            result["keyword_network"] = keyword_network(paper_keywords, hot_keywords)
            result["topic_trend"] = topic_trend(years, [
                (year, words) for (year, *_), words in zip(metadata, paper_keywords) if year is not None
            ])
        return result

    @router.get("/stats")
    def stats():
        return snapshot(include_network=True)

    @router.get("/stats/export")
    def export_stats():
        statistics = snapshot()
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(("metric", "label", "count"))
        for metric, field in (("hot_keywords", "keyword"), ("authors", "author"), ("yearly", "year")):
            writer.writerows((metric, row[field], row["count"]) for row in statistics[metric])
        return Response(output.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="stats.csv"'})

    return router
