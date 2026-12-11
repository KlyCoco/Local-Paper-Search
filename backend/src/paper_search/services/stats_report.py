"""Build the four-sheet Excel collection analysis report with native, data-linked charts."""

from datetime import datetime
from io import BytesIO
import math

import xlsxwriter

FONT = "Microsoft YaHei"
INK = "#1E1B4B"
MUTED = "#64748B"
BORDER = "#E2E8F0"
SURFACE = "#F8FAFC"
INDIGO = "#4F46E5"
INDIGO_DEEP = "#312E81"
INDIGO_SOFT = "#EEF2FF"
AMBER = "#B45309"
AMBER_SOFT = "#FFFBEB"
PALETTE = ("#4F46E5", "#0F766E", "#2563EB", "#B45309", "#BE123C", "#7C3AED", "#64748B", "#0E7490")
CHART_SHEET = "03 文献分布分析"
MAX_YEAR_GAP = 50


def _format(workbook, **properties):
    return workbook.add_format({"font_name": FONT, "font_size": 10, **properties})


def _ranked(rows: list[dict]) -> list[int]:
    ranks, previous, rank = [], None, 0
    for index, row in enumerate(rows):
        if row["count"] != previous:
            rank, previous = index + 1, row["count"]
        ranks.append(rank)
    return ranks


def _year_rows(yearly: list[dict]) -> tuple[list[dict], bool]:
    counts = {int(row["year"]): int(row["count"]) for row in yearly}
    if not counts:
        return [], False
    first, last = min(counts), max(counts)
    if last - first > MAX_YEAR_GAP:
        return [{"year": year, "count": counts[year]} for year in sorted(counts)], False
    return [{"year": year, "count": counts.get(year, 0)} for year in range(first, last + 1)], True


def _lines(text, width: int) -> int:
    units = sum(2 if ord(character) > 127 else 1 for character in str(text))
    return max(1, math.ceil(units / max(6, width - 3)))


def _row_height(texts, widths, minimum: int = 44) -> int:
    return min(150, max(minimum, 15 * max(_lines(text, width) for text, width in zip(texts, widths)) + 10))


def _insight_fact(area: dict) -> str:
    fact = area["fact"]
    if area["id"] == "associations" and area["evidence"]:
        titles = []
        for association in area["evidence"][:2]:
            for paper in association["papers"][:2]:
                if paper["title"] not in titles:
                    titles.append(paper["title"])
        if titles:
            fact += "\n证据文献：" + "；".join(titles[:4])
    return fact


def _title_block(worksheet, title: str, subtitle: str, last_col: int, title_format, subtitle_format):
    worksheet.merge_range(0, 0, 0, last_col, title, title_format)
    worksheet.set_row(0, 36)
    worksheet.merge_range(1, 0, 1, last_col, subtitle, subtitle_format)
    worksheet.set_row(1, 34)


def _print_setup(worksheet, last_row: int, last_col: int, tall_pages: int = 0):
    """A3 landscape with an explicit print area so charts and tables never clip."""
    worksheet.set_paper(8)
    worksheet.center_horizontally()
    worksheet.set_margins(left=0.25, right=0.25, top=0.4, bottom=0.65)
    worksheet.fit_to_pages(1, tall_pages)
    worksheet.print_area(0, 0, last_row, last_col)
    worksheet.set_footer("&L本地文献馆藏分析报告&C第 &P 页 / 共 &N 页&R馆藏真实数据",
                         margin=0.2)


def _chart_base(workbook, title: str):
    font = {"name": FONT, "size": 10, "color": MUTED}
    chart = workbook.add_chart({"type": "column"})
    chart.set_title({"name": title, "name_font": {"name": FONT, "size": 12, "bold": True, "color": INK}})
    chart.set_chartarea({"fill": {"color": "#FFFFFF"}, "border": {"none": True}})
    chart.set_plotarea({"fill": {"color": "#FFFFFF"}, "border": {"none": True}})
    chart.set_x_axis({
        "num_font": {"name": FONT, "size": 9, "color": MUTED},
        "line": {"color": BORDER},
        "major_tick_mark": "none",
    })
    chart.set_y_axis({
        "num_font": {"name": FONT, "size": 9, "color": MUTED},
        "name_font": {"name": FONT, "size": 9, "color": MUTED},
        "major_gridlines": {"visible": True, "line": {"color": "#EEF1F6"}},
        "line": {"none": True},
    })
    chart.set_legend({"none": True})
    return chart


def _year_chart(workbook, year_rows: list[dict], width: int = 720, height: int = 340):
    chart = _chart_base(workbook, "年度文献数量（按发表年份）")
    last_excel_row = 5 + len(year_rows)
    chart.add_series({
        "name": "文献数",
        "categories": f"='{CHART_SHEET}'!$A$6:$A${last_excel_row}",
        "values": f"='{CHART_SHEET}'!$B$6:$B${last_excel_row}",
        "fill": {"color": INDIGO},
        "border": {"none": True},
        "gap": 36,
        "data_labels": {"value": True, "font": {"name": FONT, "size": 8, "color": MUTED}},
    })
    chart.set_y_axis({"name": "篇", "name_font": {"name": FONT, "size": 9, "color": MUTED}})
    chart.set_size({"width": width, "height": height})
    return chart


def _keyword_chart(workbook, rows: list[dict]):
    chart = workbook.add_chart({"type": "bar"})
    last_excel_row = 4 + len(rows)
    chart.add_series({
        "name": "覆盖文献数",
        "categories": f"='02 研究热点分析'!$B$5:$B${last_excel_row}",
        "values": f"='02 研究热点分析'!$C$5:$C${last_excel_row}",
        "fill": {"color": INDIGO},
        "border": {"none": True},
        "gap": 40,
        "data_labels": {"value": True, "font": {"name": FONT, "size": 8, "color": MUTED}},
    })
    chart.set_title({"name": "高频关键词（前 15，按覆盖文献数）",
                     "name_font": {"name": FONT, "size": 12, "bold": True, "color": INK}})
    chart.set_chartarea({"fill": {"color": "#FFFFFF"}, "border": {"none": True}})
    chart.set_plotarea({"fill": {"color": "#FFFFFF"}, "border": {"none": True}})
    chart.set_x_axis({
        "num_font": {"name": FONT, "size": 8, "color": MUTED},
        "line": {"color": BORDER},
        "major_tick_mark": "none",
    })
    chart.set_y_axis({
        "name": "覆盖文献数",
        "name_font": {"name": FONT, "size": 9, "color": MUTED},
        "num_font": {"name": FONT, "size": 9, "color": MUTED},
        "major_gridlines": {"visible": True, "line": {"color": "#EEF1F6"}},
        "line": {"none": True},
    })
    chart.set_legend({"none": True})
    chart.set_size({"width": 600, "height": 430})
    return chart


def _file_type_chart(workbook, rows: list[dict], total: int, first_excel_row: int, last_excel_row: int):
    chart = workbook.add_chart({"type": "doughnut"})
    chart.add_series({
        "name": "文件数",
        "categories": f"='{CHART_SHEET}'!$A${first_excel_row}:$A${last_excel_row}",
        "values": f"='{CHART_SHEET}'!$B${first_excel_row}:$B${last_excel_row}",
        "points": [{"fill": {"color": PALETTE[index % len(PALETTE)]}}
                   for index in range(len(rows))],
        "border": {"color": "#FFFFFF", "width": 1.5},
        "data_labels": {"percentage": True, "font": {"name": FONT, "size": 8, "color": INK}},
    })
    chart.set_title({"name": f"文件类型构成（{total} 篇）",
                     "name_font": {"name": FONT, "size": 12, "bold": True, "color": INK}})
    chart.set_chartarea({"fill": {"color": "#FFFFFF"}, "border": {"none": True}})
    chart.set_plotarea({"fill": {"color": "#FFFFFF"}, "border": {"none": True}})
    chart.set_legend({"position": "right", "font": {"name": FONT, "size": 9, "color": MUTED}})
    chart.set_hole_size(55)
    chart.set_size({"width": 600, "height": 330})
    return chart


def _write_header(worksheet, row: int, headers: tuple[str, ...], header_format):
    for column, value in enumerate(headers):
        worksheet.write(row, column, value, header_format)
    worksheet.set_row(row, 24)


def _table_row_formats(workbook):
    base = {"border": 1, "border_color": BORDER, "valign": "vcenter"}
    return (
        _format(workbook, color=INK, **base),
        _format(workbook, color=INK, bg_color=SURFACE, **base),
        _format(workbook, color=INK, align="center", num_format="0", **base),
        _format(workbook, color=INK, align="center", num_format="0", bg_color=SURFACE, **base),
        _format(workbook, color=INK, align="center", num_format="0.0%", **base),
        _format(workbook, color=INK, align="center", num_format="0.0%", bg_color=SURFACE, **base),
    )


def build_stats_report(stats: dict) -> bytes:
    """Return a readable, editable .xlsx workbook generated from the live statistics snapshot."""
    total = int(stats.get("total", 0))
    quality = stats.get("metadata_quality", {"complete": 0, "complete_rate": 0.0, "missing_fields": []})
    insights = stats.get("insights", {})
    areas = [insights[key] for key in ("directions", "associations", "quality") if key in insights]
    generated = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")
    year_rows, filled = _year_rows(stats.get("yearly", []))
    year_known = sum(row["count"] for row in year_rows)
    year_unknown = max(0, total - year_known)
    file_types = sorted(stats.get("file_types", []), key=lambda row: (-row["count"], row["type"]))
    keywords = stats.get("hot_keywords", [])
    authors = stats.get("authors", [])
    sources = stats.get("keyword_sources", {})

    output = BytesIO()
    workbook = xlsxwriter.Workbook(output, {"in_memory": True})
    workbook.set_properties({
        "title": "本地文献馆藏分析报告",
        "subject": "当前馆藏的真实统计与可视化分析",
        "author": "本地文献库",
        "comments": "数据与统计分析页面一致；共现关系不作因果解释。",
    })

    title_format = _format(workbook, font_size=20, bold=True, color=INK, valign="vcenter")
    subtitle_format = _format(workbook, font_size=9, color=MUTED, valign="vcenter", text_wrap=True)
    section_format = _format(workbook, font_size=11, bold=True, color="#FFFFFF", bg_color=INDIGO_DEEP,
                             valign="vcenter", indent=1)
    header_format = _format(workbook, font_size=9, bold=True, color="#FFFFFF", bg_color=INDIGO,
                            align="center", valign="vcenter", border=1, border_color="#C7D2FE",
                            text_wrap=True)
    label_format = _format(workbook, font_size=9, bold=True, color=MUTED, valign="vcenter")
    note_format = _format(workbook, font_size=9, color=MUTED, text_wrap=True, valign="top")
    fact_format = _format(workbook, font_size=9.5, color=INK, text_wrap=True, valign="top",
                          border=1, border_color=BORDER)
    insight_title_format = _format(workbook, font_size=10, bold=True, color=INDIGO_DEEP, valign="top",
                                   text_wrap=True, border=1, border_color=BORDER, bg_color=INDIGO_SOFT)
    metric_label_format = _format(workbook, font_size=9, color=MUTED, valign="vcenter", border=1,
                                  border_color=BORDER, bg_color=SURFACE)
    metric_value_format = _format(workbook, font_size=13, bold=True, color=INDIGO_DEEP, valign="vcenter",
                                  align="center", border=1, border_color=BORDER)
    metric_percent_format = _format(workbook, font_size=13, bold=True, color=INDIGO_DEEP, valign="vcenter",
                                    align="center", num_format="0.0%", border=1, border_color=BORDER)
    metric_note_format = _format(workbook, font_size=9, color=MUTED, valign="vcenter", border=1,
                                 border_color=BORDER)
    table_base = _table_row_formats(workbook)

    # --- 01 馆藏分析总览 -------------------------------------------------
    overview = workbook.add_worksheet("01 馆藏分析总览")
    overview.hide_gridlines(2)
    overview.set_tab_color(INDIGO_DEEP)
    overview.set_zoom(90)
    overview.set_landscape()
    overview.set_column("A:A", 16)
    overview.set_column("B:C", 44)
    overview.set_column("D:D", 38)
    overview.set_column("E:E", 2)
    overview.set_column("F:F", 14)
    overview.set_column("G:G", 14)
    overview.set_column("H:H", 18)
    _print_setup(overview, 38, 7, tall_pages=1)
    _title_block(
        overview, "本地文献馆藏分析报告",
        f"生成时间：{generated}　｜　数据范围：当前有效馆藏 {total} 篇　｜　"
        "统计口径：关键词与作者按馆藏去重，年度图仅统计已录入发表年份的文献",
        7, title_format, subtitle_format,
    )
    overview.merge_range(3, 0, 3, 3, "核心洞察", section_format)
    overview.set_row(3, 24)
    for column, value in enumerate(("分析领域", "数据事实", "分析解读", "行动建议")):
        overview.write(4, column, value, header_format)
    overview.set_row(4, 24)

    for index, area in enumerate(areas):
        row = 5 + index
        fact = _insight_fact(area)
        overview.write(row, 0, area["title"], insight_title_format)
        overview.write(row, 1, fact, fact_format)
        overview.write(row, 2, area["interpretation"], fact_format)
        overview.write(row, 3, area["action"], fact_format)
        overview.set_row(row, _row_height((area["title"], fact, area["interpretation"], area["action"]),
                                          (16, 44, 44, 38), 64))

    overview.merge_range(3, 5, 3, 7, "核心指标", section_format)
    for column, value in enumerate(("指标", "数值", "说明")):
        overview.write(4, 5 + column, value, header_format)
    metrics = (
        ("馆藏文献", total, "0", "当前有效文献"),
        ("研究关键词", len(keywords), "0", "去重后关键词"),
        ("馆藏作者", len(authors), "0", "去重后署名作者"),
        ("元数据完整率", float(quality.get("complete_rate", 0.0)), "0.0%",
         f"{quality.get('complete', 0)}/{total} 篇完整"),
    )
    for offset, (label, value, number_format, note) in enumerate(metrics):
        row = 5 + offset
        overview.write(row, 5, label, metric_label_format)
        value_format = metric_percent_format if number_format == "0.0%" else metric_value_format
        overview.write(row, 6, value, value_format)
        overview.write(row, 7, note, metric_note_format)
        overview.set_row(row, 28)

    if year_rows:
        overview.insert_chart(12, 0, _year_chart(workbook, year_rows, width=900, height=410),
                              {"x_offset": 4, "y_offset": 4})
        chart_note = (f"年度图覆盖 {year_known} 篇有发表年份的文献；"
                      f"{year_unknown} 篇年份未知，未按 0 计入。")
        if not filled:
            chart_note += " 年份跨度超过 50 年，图中仅保留实际出现的年份。"
    else:
        chart_note = "当前没有可绘制的发表年份数据。"
    overview.merge_range(36, 0, 36, 7, chart_note, note_format)
    overview.set_row(36, 28)
    overview.merge_range(38, 0, 38, 7,
                         "说明：本报告使用当前馆藏真实数据；共现关系只表示关键词出现在同一文献中，"
                         "不代表因果或学科总体趋势。",
                         note_format)
    overview.set_row(38, 28)

    # --- 02 研究热点分析 -------------------------------------------------
    keyword_sheet = workbook.add_worksheet("02 研究热点分析")
    keyword_sheet.hide_gridlines(2)
    keyword_sheet.set_tab_color(INDIGO)
    keyword_sheet.set_zoom(90)
    keyword_sheet.set_landscape()
    keyword_sheet.set_column("A:A", 7)
    keyword_sheet.set_column("B:B", 34)
    keyword_sheet.set_column("C:D", 12)
    keyword_sheet.set_column("E:H", 11)
    _title_block(
        keyword_sheet, "研究热点分析",
        f"关键词共 {len(keywords)} 个；覆盖率 = 覆盖文献数 / 馆藏总数 {total}；"
        "来源拆分按关键词的统计来源计数，同一文献只计一次。",
        7, title_format, subtitle_format,
    )
    _write_header(keyword_sheet, 3,
                  ("排名", "关键词", "覆盖文献数", "覆盖率",
                   "原文", "自动提取", "人工保存", "其他来源"), header_format)
    ranks = _ranked(keywords)
    for index, row in enumerate(keywords):
        sheet_row = 4 + index
        origin = sources.get(row["keyword"], {})
        original = int(origin.get("original", 0))
        generated = int(origin.get("generated", 0))
        manual = int(origin.get("manual", 0))
        other = max(0, int(row["count"]) - original - generated - manual)
        alternating = index % 2 == 1
        keyword_sheet.write_number(sheet_row, 0, ranks[index], table_base[2 if not alternating else 3])
        keyword_sheet.write(sheet_row, 1, row["keyword"], table_base[0 if not alternating else 1])
        keyword_sheet.write_number(sheet_row, 2, int(row["count"]), table_base[2 if not alternating else 3])
        keyword_sheet.write_number(sheet_row, 3, row["count"] / total if total else 0.0,
                                   table_base[4 if not alternating else 5])
        for column, count in zip((4, 5, 6, 7), (original, generated, manual, other)):
            keyword_sheet.write_number(sheet_row, column, count, table_base[2 if not alternating else 3])
        keyword_sheet.set_row(sheet_row, 20)
    last_keyword_row = 3 + len(keywords)
    if keywords:
        keyword_sheet.autofilter(3, 0, last_keyword_row, 7)
        keyword_sheet.freeze_panes(4, 0)
        keyword_sheet.conditional_format(4, 3, last_keyword_row, 3, {
            "type": "data_bar", "bar_color": "#A5B4FC", "bar_solid": True,
        })
        top_keywords = keywords[:15]
        keyword_sheet.insert_chart(4, 9, _keyword_chart(workbook, top_keywords),
                                   {"x_offset": 12, "y_offset": 4})
        keyword_sheet.merge_range(last_keyword_row + 2, 0, last_keyword_row + 2, 7,
                                  "说明：排名并列时名次相同；图表展示前 15 个关键词，完整数据保留在本表中。",
                                  note_format)
        keyword_sheet.set_row(last_keyword_row + 2, 26)
        keyword_last_row = last_keyword_row + 2
    else:
        keyword_sheet.merge_range(4, 0, 4, 7, "当前没有可统计的关键词。", note_format)
        keyword_last_row = 4
    _print_setup(keyword_sheet, keyword_last_row, 18)
    if keywords:
        keyword_sheet.repeat_rows(3, 3)

    # --- 03 文献分布分析 -------------------------------------------------
    distribution = workbook.add_worksheet(CHART_SHEET)
    distribution.hide_gridlines(2)
    distribution.set_tab_color("#0F766E")
    distribution.set_zoom(90)
    distribution.set_landscape()
    distribution.set_column("A:A", 16)
    distribution.set_column("B:B", 12)
    distribution.set_column("C:C", 16)
    distribution.set_column("D:D", 20)
    distribution.set_column("E:E", 2)
    _title_block(
        distribution, "文献分布分析",
        f"馆藏总数 {total} 篇；年度统计仅使用已录入年份，年份未知的文献单列，不计入年度图。",
        3, title_format, subtitle_format,
    )
    distribution.merge_range(3, 0, 3, 3, "发表年份分布", section_format)
    distribution.set_row(3, 24)
    _write_header(distribution, 4, ("年份", "文献数", "占馆藏比例", "口径说明"), header_format)
    for index, row in enumerate(year_rows):
        sheet_row = 5 + index
        alternating = index % 2 == 1
        distribution.write_number(sheet_row, 0, row["year"], table_base[2 if not alternating else 3])
        distribution.write_number(sheet_row, 1, row["count"], table_base[2 if not alternating else 3])
        distribution.write_number(sheet_row, 2, row["count"] / total if total else 0.0,
                                  table_base[4 if not alternating else 5])
        distribution.write(sheet_row, 3, "已录入年份", table_base[0 if not alternating else 1])
        distribution.set_row(sheet_row, 20)
    year_last_row = 5 + max(0, len(year_rows) - 1)
    if year_unknown:
        unknown_row = year_last_row + 1
        unknown_format = _format(workbook, color=AMBER, bg_color=AMBER_SOFT, border=1,
                                 border_color="#FDE68A", valign="vcenter")
        unknown_number = _format(workbook, color=AMBER, bg_color=AMBER_SOFT, border=1,
                                 border_color="#FDE68A", align="center", num_format="0", valign="vcenter")
        unknown_percent = _format(workbook, color=AMBER, bg_color=AMBER_SOFT, border=1,
                                  border_color="#FDE68A", align="center", num_format="0.0%",
                                  valign="vcenter")
        distribution.write(unknown_row, 0, "年份未知", unknown_format)
        distribution.write_number(unknown_row, 1, year_unknown, unknown_number)
        distribution.write_number(unknown_row, 2, year_unknown / total if total else 0.0, unknown_percent)
        distribution.write(unknown_row, 3, "未计入年度图", unknown_format)
        distribution.set_row(unknown_row, 20)
        year_last_row = unknown_row
    if year_rows:
        distribution.autofilter(4, 0, year_last_row, 3)
        distribution.freeze_panes(5, 0)
        distribution.insert_chart(4, 5, _year_chart(workbook, year_rows),
                                  {"x_offset": 12, "y_offset": 4})
        year_note_row = year_last_row + 2
        year_note = (f"年度图覆盖 {year_known} 篇；{year_unknown} 篇年份未知。"
                     + ("" if filled else " 年份跨度超过 50 年，图中仅保留实际出现的年份。"))
        distribution.merge_range(year_note_row, 0, year_note_row, 3, year_note, note_format)
        distribution.set_row(year_note_row, 26)
        distribution_last_row = year_note_row
    else:
        year_note_row = 5
        distribution.merge_range(5, 0, 5, 3, "当前没有可统计的发表年份。", note_format)
        distribution_last_row = 5

    file_section_row = max(year_note_row + 3, 5)
    distribution.merge_range(file_section_row, 0, file_section_row, 3, "文件类型构成", section_format)
    distribution.set_row(file_section_row, 24)
    _write_header(distribution, file_section_row + 1, ("文件类型", "文献数", "占馆藏比例"),
                  header_format)
    for index, row in enumerate(file_types):
        sheet_row = file_section_row + 2 + index
        alternating = index % 2 == 1
        distribution.write(sheet_row, 0, row["type"], table_base[0 if not alternating else 1])
        distribution.write_number(sheet_row, 1, int(row["count"]),
                                  table_base[2 if not alternating else 3])
        distribution.write_number(sheet_row, 2, row["count"] / total if total else 0.0,
                                  table_base[4 if not alternating else 5])
        distribution.set_row(sheet_row, 20)
    if file_types:
        first_file_excel_row = file_section_row + 3
        last_file_excel_row = first_file_excel_row + len(file_types) - 1
        distribution.insert_chart(
            file_section_row, 5,
            _file_type_chart(workbook, file_types, total, first_file_excel_row, last_file_excel_row),
            {"x_offset": 12, "y_offset": 0},
        )
        file_note_row = file_section_row + 2 + len(file_types) + 1
        distribution.merge_range(file_note_row, 0, file_note_row, 3,
                                  "说明：占比以馆藏总数为分母；图例与扇区颜色一一对应。", note_format)
        distribution.set_row(file_note_row, 24)
        distribution_last_row = file_note_row
    else:
        distribution.merge_range(file_section_row + 2, 0, file_section_row + 2, 3,
                                  "当前没有可统计的文件类型。", note_format)
        distribution_last_row = file_section_row + 2
    _print_setup(distribution, distribution_last_row, 16, tall_pages=1)

    # --- 04 作者统计 -----------------------------------------------------
    author_sheet = workbook.add_worksheet("04 作者统计")
    author_sheet.hide_gridlines(2)
    author_sheet.set_tab_color("#7C3AED")
    author_sheet.set_zoom(90)
    author_sheet.set_landscape()
    author_sheet.set_column("A:A", 8)
    author_sheet.set_column("B:B", 34)
    author_sheet.set_column("C:C", 14)
    author_sheet.set_column("D:D", 14)
    _title_block(
        author_sheet, "作者统计",
        f"共 {len(authors)} 位署名作者；按当前馆藏中作为署名作者出现的文献数统计，"
        "同一文献内重复署名只计一次，不代表作者全部发表量。",
        3, title_format, subtitle_format,
    )
    _write_header(author_sheet, 3, ("排名", "作者", "馆藏文献数", "占馆藏比例"), header_format)
    author_ranks = _ranked(authors)
    for index, row in enumerate(authors):
        sheet_row = 4 + index
        alternating = index % 2 == 1
        author_sheet.write_number(sheet_row, 0, author_ranks[index], table_base[2 if not alternating else 3])
        author_sheet.write(sheet_row, 1, row["author"], table_base[0 if not alternating else 1])
        author_sheet.write_number(sheet_row, 2, int(row["count"]), table_base[2 if not alternating else 3])
        author_sheet.write_number(sheet_row, 3, row["count"] / total if total else 0.0,
                                  table_base[4 if not alternating else 5])
        author_sheet.set_row(sheet_row, 18)
    if authors:
        last_author_row = 3 + len(authors)
        author_sheet.autofilter(3, 0, last_author_row, 3)
        author_sheet.freeze_panes(4, 0)
        author_sheet.conditional_format(4, 2, last_author_row, 2, {
            "type": "data_bar", "bar_color": "#C7D2FE", "bar_solid": True,
        })
        author_sheet.merge_range(last_author_row + 2, 0, last_author_row + 2, 3,
                                 "说明：排名并列时名次相同；数据条长度按馆藏文献数线性映射。",
                                 note_format)
        author_sheet.set_row(last_author_row + 2, 26)
        author_last_row = last_author_row + 2
    else:
        author_sheet.merge_range(4, 0, 4, 3, "当前没有可统计的作者数据。", note_format)
        author_last_row = 4
    _print_setup(author_sheet, author_last_row, 3)
    if authors:
        author_sheet.repeat_rows(3, 3)

    workbook.close()
    return output.getvalue()
