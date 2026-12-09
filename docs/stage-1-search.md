# 第一阶段搜索、预览和导出验收

搜索和导出复用 `SearchIndex` 与 `SearchQuery`。每次请求从同一次 SQLite 读事务取得有效文献的当前版元数据和正文，再构建内存索引。

## 复现

在仓库根目录运行。脚本复用入库验收的两页 `扫描.pdf`，启动仅监听 `127.0.0.1` 的临时 Uvicorn 服务并导入独立 SQLite 库。验收后清理临时服务和数据，另存通过 HTTP 下载的第二页预览。

```powershell
$libraryPython = '.\.venv\Scripts\python.exe'
& $libraryPython -m pip install -r backend/requirements-ocr.txt python-docx python-pptx Pillow
$env:PYTHONPATH = 'backend/src'
& $libraryPython -X utf8 backend/tests/stage1_search_smoke.py --preview-output data/stage1-search-page-2.png
```

## 请求与实测结果

2026-12-09 在 Windows、Python 3.13.6 上运行。样本第一页有文字层，第二页为含 `SCANNED ARCHIVE RECORD` 的扫描图像。验收先导入 V1，再替换第一页并重新导入，沿用 `paper_id=1` 生成 V2。

| HTTP 请求 | 实测 |
| --- | --- |
| `GET /api/v1/search?q=SCANNED&mode=exact&page_size=1` | 200，`total=1`，命中 `paper_id=1`、`version=2`、`page=2`，`location={"kind":"pdf_page","number":2}`。 |
| `GET /api/v1/papers/1/versions/2/preview?page=2` | 实际请求搜索返回的 `preview_url`，得到 200、`image/png`、893 × 1263。PNG 与 V2 原件第二页的独立渲染逐字节一致，目视可见 `SCANNED ARCHIVE RECORD`。 |
| `GET /api/v1/search/export?q=SCANNED&mode=exact` | 200，下载 `search-results.csv`，UTF-8，包含全部 1 条命中，编号为 `1`。 |
| `GET /api/v1/search?q=NATIVE&mode=exact` | V1 命中 1 条，更新到 V2 后命中 0 条。 |

再通过入库接口导入结构化样本，验证关键词、作者和年份条件组合，以及分页和全量导出的关系。以下为脚本发出的查询，关键词为“索引”，作者为“甲”。

```http
GET /api/v1/search?q=SCANNED&mode=exact&keyword=%E7%B4%A2%E5%BC%95&author=%E7%94%B2&year_from=2024&year_to=2025&page=1&page_size=1
GET /api/v1/search?q=SCANNED&mode=exact&keyword=%E7%B4%A2%E5%BC%95&author=%E7%94%B2&year_from=2024&year_to=2025&page=2&page_size=1
GET /api/v1/search/export?q=SCANNED&mode=exact&keyword=%E7%B4%A2%E5%BC%95&author=%E7%94%B2&year_from=2024&year_to=2025&page_size=1
```

三个请求均返回 200。搜索两页均报告 `total=2`，分别返回编号 `2` 和 `3`。CSV 一次导出 `2、3` 两条命中，列顺序符合 API 契约，并保留保存的摘要。非法模式、超限页大小和倒置年份范围均返回 422，错误码为 `invalid_parameters`。

在临时 SQLite 库中将编号 `2` 标记为已删除后，用同组条件复查，搜索和导出均只返回编号 `3`。

本次 OCR 把 `ARCHIVE` 识别为 `ARCHVE`。`SCANNED` 正确识别并定位到第二页。

## 合并 GitHub 检索后的课件复验

本地 `main` 快进到 `886d11b` 后，主应用仍只各注册一次 `GET /api/v1/search` 和 `GET /api/v1/search/export`。远端分词、倒排、排序和前端请求字段沿用原实现。合并后的搜索参数校验沿用远端 `invalid_query` 错误码。

使用入库验收脚本生成的真实 `课件.pptx`，由 LibreOffice 26.8.3.1 转换预览。第二张原本标记为隐藏。脚本修改第一张后重新导入为 V2，保留第二张及其页序。复现时可通过 `PATH` 或 `PAPER_SEARCH_SOFFICE` 提供 LibreOffice。

```powershell
$libraryPython = '.\.venv\Scripts\python.exe'
$env:PYTHONPATH = 'backend/src'
& $libraryPython -X utf8 backend/tests/stage1_search_smoke.py --slides --preview-output data/merged-search-slide-2.png
```

| 操作 | 合并后实测 |
| --- | --- |
| `GET /api/v1/search?q=SECOND&mode=exact&page_size=1` | 200，命中 `paper_id=1`、`version=2`、`page=2`，`location={"kind":"slide","number":2}`。 |
| 请求返回的 `/api/v1/papers/1/versions/2/preview?page=2` | 200，1080 × 810 的 PNG 与导入时保存的 V2 第二张独立逐字节比对一致，显示 `SECOND SLIDE`。 |
| `GET /api/v1/search?q=FIRST&mode=exact` | V1 命中 1 条，更新至 V2 后命中 0 条。 |
| 相同关键词、作者和年份条件下分页查询与 CSV 导出 | 两页分别返回 `2` 和 `3`，全量 CSV 按相同顺序导出 `2、3`，两条摘要与原数据一致。用课件专用筛选查询编号 `1` 时，导出同样保留其保存的摘要。 |
| `DELETE /api/v1/papers/2` | 204，使用原组合条件再次检索和导出均只返回 `3`。 |
| 移出原始课件后 `POST /api/v1/folders/1/sync` | 回收 1 篇，课件专用搜索和导出均为空，原预览 URL 返回 404。 |

结构化筛选请求与首次验收相同，将 `q=SCANNED` 改为 `q=SECOND` 即可。课件专用筛选使用 `keyword=课件定位`、`author=课件作者` 和 `year_from=2025`。

## 合并后的万条性能实验

```powershell
.\.venv\Scripts\python.exe -X utf8 backend/scripts/benchmark_search.py --repeats 31
```

样本包含 10,000 条记录和 30 种正文。两种方法共用分词结果和筛选规则，四组查询分页前的完整编号集合均一致。两种方法交替各计时 31 次，表中为返回全部编号的耗时中位数。

| 精确查询 | 命中数 | 逐篇扫描（ms） | 倒排检索（ms） | 加速比 |
| --- | ---: | ---: | ---: | ---: |
| 队列 | 1,665 | 1.3088 | 0.3388 | 3.86× |
| 倒排索引 查询延迟 | 1,668 | 1.2823 | 0.9084 | 1.41× |
| 关键词共现，作者江言之，2024–2025 年 | 148 | 1.2726 | 0.6293 | 2.02× |
| `no_unique_term_917284` | 0 | 1.1044 | 0.0031 | 356.26× |

从共用的分词结果构建倒排索引耗时 **7,427.82 ms**。JSON 读取、分词、排序和分页均在上述计时之外。
