"""Derive collection-level narratives from the same records used by the statistics page."""

from collections import Counter

QUALITY_FIELDS = (
    ("year", "发表年份"),
    ("keywords", "关键词"),
    ("authors", "作者"),
    ("abstract", "摘要"),
)
SMALL_SAMPLE = 30


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _missing(document: dict, field: str) -> bool:
    if field == "year":
        return document["year"] is None
    if field == "keywords":
        return not document["terms"]
    if field == "authors":
        return not document["authors"]
    return not str(document["abstract"] or "").strip()


def metadata_quality(documents: list[dict]) -> dict:
    total = len(documents)
    missing_fields = []
    for field, label in QUALITY_FIELDS:
        missing = sum(1 for document in documents if _missing(document, field))
        missing_fields.append({
            "field": field,
            "label": label,
            "missing": missing,
            "present": total - missing,
            "coverage": (total - missing) / total if total else 0.0,
        })
    complete = sum(1 for document in documents
                   if not any(_missing(document, field) for field, _ in QUALITY_FIELDS))
    return {
        "total": total,
        "complete": complete,
        "complete_rate": complete / total if total else 0.0,
        "missing_fields": missing_fields,
    }


def theme_associations(documents: list[dict], paper_keywords: list[set[str]],
                       links: list[dict], limit: int = 3) -> list[dict]:
    """Attach paper evidence to the strongest keyword pairs in the co-occurrence graph."""
    total = len(documents)
    coverage = Counter(keyword for keywords in paper_keywords for keyword in keywords)
    associations = []
    for link in links:
        if len(associations) >= limit:
            break
        source, target = link["source"], link["target"]
        matching = [document for document, keywords in zip(documents, paper_keywords)
                    if source in keywords and target in keywords]
        if not matching:
            continue
        union = sum(1 for keywords in paper_keywords if source in keywords or target in keywords)
        papers = sorted(
            matching,
            key=lambda document: (document["year"] is None, -(document["year"] or 0), -document["paper_id"]),
        )
        associations.append({
            "source": source,
            "target": target,
            "count": len(matching),
            "union_count": union,
            "share": len(matching) / union if union else 0.0,
            "source_coverage": coverage[source] / total if total else 0.0,
            "target_coverage": coverage[target] / total if total else 0.0,
            "papers": [{"paper_id": document["paper_id"], "title": document["title"],
                        "year": document["year"]} for document in papers[:3]],
        })
    return associations


def _direction_insight(total: int, hot_keywords: list[dict]) -> dict:
    if total == 0:
        return {
            "id": "directions", "title": "核心研究方向",
            "fact": "当前没有有效馆藏，无法形成主题统计。",
            "interpretation": "研究方向需要至少一篇带关键词的有效文献才能判断。",
            "action": "先导入文献或恢复已删除文献，并确认关键词已录入。",
            "evidence": [],
        }
    if not hot_keywords:
        return {
            "id": "directions", "title": "核心研究方向",
            "fact": f"馆藏共有 {total} 篇有效文献，但没有可统计的关键词。",
            "interpretation": "关键词元数据可能缺失或尚未完成提取，无法判断当前馆藏的主题结构。",
            "action": "在文献管理中补全关键词，或执行元数据补全后刷新本页。",
            "evidence": [],
        }

    evidence = [{
        "keyword": row["keyword"],
        "count": row["count"],
        "coverage": row["count"] / total,
    } for row in hot_keywords[:4]]
    top = evidence[0]
    fact = (f"以高频关键词为代理指标，覆盖率最高的是「{top['keyword']}」，"
            f"覆盖 {top['count']}/{total} 篇（{_pct(top['coverage'])}）。")
    if len(evidence) > 1:
        lowest = min(item["coverage"] for item in evidence)
        highest = max(item["coverage"] for item in evidence)
        fact += (f"前 {len(evidence)} 个主题的覆盖率为 {_pct(lowest)}–{_pct(highest)}。"
                 if lowest != highest else f"前 {len(evidence)} 个主题的覆盖率均为 {_pct(highest)}。")

    if top["coverage"] >= 0.30:
        interpretation = "最高频主题在馆藏中具有较高集中度，可作为当前馆藏的核心主题。"
    elif top["coverage"] >= 0.15:
        interpretation = "馆藏已出现一定的主题集中度，但单一主题的覆盖率仍有限，不能代表完整研究布局。"
    else:
        interpretation = "最高主题覆盖率不足 15%，关键词分布较分散，当前馆藏尚无明显主导方向。"
    if top["count"] < 3:
        interpretation += f"最高频主题仅见于 {top['count']} 篇，方向判断的稳定性有限。"

    if top["coverage"] >= 0.15:
        action = (f"可围绕「{top['keyword']}」继续扩充文献；同时核对同义关键词是否已统一，"
                  "避免同一主题被拆分后低估覆盖率。")
    else:
        action = ("建议先统一同义关键词并核对标注，再结合研究目标补充文献；"
                  "当前不宜仅凭高频词收缩研究范围。")
    return {
        "id": "directions", "title": "核心研究方向",
        "fact": fact, "interpretation": interpretation, "action": action,
        "evidence": evidence,
    }


def _association_insight(total: int, associations: list[dict]) -> dict:
    if total == 0:
        return {
            "id": "associations", "title": "主题关联发现",
            "fact": "当前没有有效馆藏，无法计算关键词共现。",
            "interpretation": "共现分析需要至少一篇带关键词的有效文献。",
            "action": "先导入文献并补全关键词。",
            "evidence": [],
        }
    if not associations:
        return {
            "id": "associations", "title": "主题关联发现",
            "fact": "当前高频关键词之间没有可报告的共现关系。",
            "interpretation": "这通常表示关键词分散在不同文献中，或关键词标注不足；不能据此判断主题之间没有关联。",
            "action": "先检查关键词覆盖率与标注一致性，待样本扩大后再观察共现结构。",
            "evidence": [],
        }

    strongest = associations[0]
    fact = (f"共现最强的关联为「{strongest['source']}」↔「{strongest['target']}」，"
            f"共同出现于 {strongest['count']} 篇；在包含任一主题的 "
            f"{strongest['union_count']} 篇中占 {_pct(strongest['share'])}。")
    if len(associations) > 1:
        fact += f"另有 {len(associations) - 1} 组共现进入前列。"
    interpretation = ("共现只说明关键词在同一文献中同时出现，受标注习惯与馆藏规模影响，"
                      "不能解释为因果关系或学科趋势。")
    if strongest["count"] < 3:
        interpretation += f"最强关联仅涉及 {strongest['count']} 篇，证据有限。"
    return {
        "id": "associations", "title": "主题关联发现",
        "fact": fact,
        "interpretation": interpretation,
        "action": "可下钻核对共同文献；若关联与预期不符，优先检查关键词标注，而不是据此推断主题关系。",
        "evidence": associations,
    }


def _quality_insight(total: int, quality: dict) -> dict:
    if total == 0:
        return {
            "id": "quality", "title": "馆藏质量诊断",
            "fact": "当前没有有效馆藏，无法评估元数据完整度。",
            "interpretation": "质量诊断需要至少一篇有效文献。",
            "action": "先导入文献，再查看本页的元数据缺口。",
            "evidence": [],
        }

    missing = [item for item in quality["missing_fields"] if item["missing"]]
    complete = quality["complete"]
    rate = quality["complete_rate"]
    fact = f"核心元数据完整的有 {complete}/{total} 篇（{_pct(rate)}）。"
    if missing:
        fact += "缺失情况：" + "、".join(
            f"{item['label']} {item['missing']} 篇" for item in missing
        ) + "。"
    else:
        fact += "发表年份、关键词、作者与摘要均已填写。"

    year_missing = next((item["missing"] for item in quality["missing_fields"]
                         if item["field"] == "year"), 0)
    keyword_missing = next((item["missing"] for item in quality["missing_fields"]
                            if item["field"] == "keywords"), 0)
    if year_missing:
        interpretation = (f"发表年份缺失 {year_missing} 篇，年度分布只覆盖 {total - year_missing} 篇；"
                          "未知年份没有按 0 计入年度图。")
    elif keyword_missing:
        interpretation = (f"关键词缺失 {keyword_missing} 篇，词云、关键词排行与共现分析"
                          "只覆盖已标注关键词的文献。")
    else:
        interpretation = "核心字段已覆盖全部馆藏，统计图表的样本范围与馆藏一致。"

    if missing:
        ordered = [item for field in ("year", "keywords", "authors", "abstract")
                   for item in [next((entry for entry in missing if entry["field"] == field), None)]
                   if item]
        priorities = "、".join(f"{item['label']}（{item['missing']} 篇）" for item in ordered[:2])
        action = (f"优先补齐{priorities}，其余缺口随后处理；"
                  "补全后刷新本页并重新导出分析报告。")
    else:
        action = "保持当前标注质量；新增文献入库后复核年份、作者、关键词与摘要。"
    return {
        "id": "quality", "title": "馆藏质量诊断",
        "fact": fact, "interpretation": interpretation, "action": action,
        "evidence": quality["missing_fields"],
    }


def collection_insights(total: int, hot_keywords: list[dict], quality: dict,
                        associations: list[dict]) -> dict:
    if total == 0:
        sample_note = "当前暂无有效馆藏，统计结论需在导入文献后生成。"
    elif total < SMALL_SAMPLE:
        sample_note = (f"当前馆藏 {total} 篇，样本量较小；以下结论仅描述本馆藏，不代表学科总体，"
                       "共现关系不作因果解释。")
    else:
        sample_note = (f"以下结论基于当前馆藏 {total} 篇有效文献，仅用于馆藏描述，"
                       "不外推为学科总体结论；共现关系不作因果解释。")
    return {
        "small_sample": total < SMALL_SAMPLE,
        "sample_note": sample_note,
        "directions": _direction_insight(total, hot_keywords),
        "associations": _association_insight(total, associations),
        "quality": _quality_insight(total, quality),
    }
