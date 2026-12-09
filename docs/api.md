# 本地文献管理系统 API

本页约定 Vue 前端与 FastAPI 后端的首版接口，供开发和联调使用。已实现目录绑定和同步、文献导入与版本读取、元数据编辑、回收恢复、检索、统计、RSS 推荐和检索性能对比。安装和使用见 [README](../README.md)。

## 公共约定

- 所有路径相对于 `/api/v1`。字段使用 snake_case，JSON 和文本使用 UTF-8。
- 文献使用稳定的正整数 `paper_id`。作者和关键词始终为字符串数组；未知年份、页码和原文链接用 `null`。
- 分页列表从 `page=1` 开始，`page_size` 默认 20，上限 100。分页响应包含 `items`、`total`、`page`、`page_size`；`total` 是分页前的记录数。
- 参数错误返回 422，文献或版本不存在返回 404，源文件状态冲突返回 409。JSON 错误格式统一为 `{"error":{"code":"paper_not_found","message":"文献不存在"}}`。界面可直接显示 message。

## 受管理文件夹与导入

本地用户在应用内通过本机文件夹选择器绑定资料目录。后端保存目录绑定，前端通过目录编号和相对路径选择原件。后端只操作已绑定目录内经解析的真实文件；版本快照和预览单独保存在应用数据目录，避免被当成新资料反复导入。

| 方法与路径 | 请求 | 成功响应 |
| --- | --- | --- |
| POST /folders/select | 打开本机文件夹选择器 | 200，返回 folder_id、display_path；用户取消返回 204 |
| GET /folders/{folder_id}/files | 已绑定的目录编号 | 200，返回 items，每项含 relative_path |
| POST /papers/import | JSON，见下例；结构化 CSV、TXT 也可用 multipart 的 files 字段批量上传 | 200，返回逐项结果 |
| POST /folders/{folder_id}/sync | 应用启动或用户点“刷新”时调用 | 200，返回新版本数 versioned 和移入平台回收站的文献数 trashed；目录不可访问返回 503，保留上一次状态 |

**选择受管理原件**

```json
{"folder_id":1,"relative_paths":["课程/信息检索课件.pdf"]}
```

- 同一目录绑定、同一规范化路径对应同一篇文件型文献。首次入库为 V1；与当前版内容一致时跳过，内容变化后再次导入或同步时追加版本。不同路径的同名文件各自建档。每版保存原件快照、提取文本和定位信息；新版本解析成功后一起切换当前版本与索引，失败时仍可使用旧版。
- CSV 每条数据记录对应一篇文献，表头为 `title,authors,year,keywords,abstract`，title 必填，authors 和 keywords 单元格内用半角分号分隔。TXT 模板首个非空行以已知字段开头，每行写 `字段名=值`，记录间留空行；普通 TXT 按文件型文献处理。批量记录保存来源和从 1 起算的记录号，CSV 表头、空行和带引号的字段内换行不占用记录号。同格式、字节相同的批次再次导入时跳过已有记录。批量文件是导入载体，行记录的编辑、删除和恢复在库内进行。浏览器直接上传仅用于这种结构化导入，上传记录的 `source_path` 为 `null`。
- 文本 PDF 按原页提取，扫描 PDF 的图像页经 OCR 后可检索。PPT/PPTX 按幻灯片提取，旧版 PPT 先转换；DOC/DOCX 生成固定分页预览，普通 TXT、MD 按预览分页。索引和预览共用该版本的页序。缺少转换器、OCR 失败等情况在逐项结果中显示具体原因。
- PDF 导入会尝试从文档属性和首页文字提取标题、作者、发表年份、摘要及作者关键词。没有可靠信息时，标题沿用文件名，其余字段留空。重复导入内容未变的 PDF 也会尝试补录，保留手工编辑字段和已有非空值（旧版生成的文件名标题可以被识别到的标题替换）。补录不增加原件版本，逐项结果仍为 `skipped`，实际补录时另返回 `metadata_updated: true` 和说明。发表年份不使用 PDF 创建或修改日期。
- 每项 status 为 imported、versioned、skipped 或 failed；批次返回四个同名计数。row 为批量记录号，普通文件或尚未定位到记录的载体错误为 null。失败项通过 `message` 给出原因，`paper_id` 和 `version` 为 null；个别文件或记录失败时保留其余成功项。
- 同步检查已入库的有效文件型文献。原件内容变化并成功解析时追加一版，确认缺失时整篇回收。解析失败保留当前版并记录原因。绑定目录不可访问或扫描失败时返回 503，保留同步前的状态。新增文件通过导入登记，批量记录始终在库内维护。

```json
{
  "imported": 0, "versioned": 1, "skipped": 0, "failed": 0,
  "items": [
    {"source_name":"信息检索课件.pdf","row":null,"status":"versioned","paper_id":17,"version":2,"message":"已保存 V2"}
  ]
}
```

## 文献、历史版本与回收站

| 方法与路径 | 请求或行为 | 成功响应 |
| --- | --- | --- |
| GET /papers | page、page_size | 200，分页列出有效文献，每篇只显示当前版 |
| GET /papers/{paper_id} | 详情；source_path 供用户核对删除目标 | 200，当前记录，附当前版本的 `text_segments` |
| PATCH /papers/{paper_id} | JSON，可修改 title、authors、year、keywords、abstract | 200，更新后的文献记录；同步刷新搜索和统计 |
| GET /papers/{paper_id}/file | 获取当前版原件 | 200，二进制和文件名；批量行记录无独立原件时返回 404 |
| GET /papers/{paper_id}/versions | 查看历史，最新在前 | 200，items 含 version、created_at、is_current、file_url、page_count |
| GET /papers/{paper_id}/versions/{version}/file | 读取指定版本的快照 | 200，下载该版本原件 |
| GET /papers/{paper_id}/versions/{version}/preview | 查询参数 page，从 1 起算，默认 1 | 200，指定页或幻灯片的 `image/png` 预览；越界返回 422 |
| DELETE /papers/{paper_id} | 界面先显示源路径并确认；可通过查询参数 `expected_version` 传入确认时的版本 | 204，移入回收站；重复删除已回收的同一编号也返回 204 |
| GET /trash | page、page_size | 200，分页返回已回收记录，含 paper_id、title、deleted_at、version_count |
| POST /trash/{paper_id}/restore | 恢复整篇及历史版本 | 200，恢复后的当前记录；原路径被其他文件占用返回 409 |

**文献列表单项示例**

```json
{
  "paper_id": 17, "title": "信息检索课件", "authors": ["陈老师"], "year": 2025,
  "keywords": ["信息检索", "倒排索引"], "abstract": "介绍如何根据词查找文献。",
  "source_name": "信息检索课件.pdf", "source_path": "示例资料/课程/信息检索课件.pdf",
  "version": 2, "version_count": 2, "page_count": 12, "text_status": "ready", "file_url": "/api/v1/papers/17/file"
}
```

- PATCH 只更新请求中提供的字段。`year` 用 `null` 清空，作者和关键词用空数组清空，摘要用空字符串清空。元数据编辑沿用当前版本号，结构化行的正文片段随元数据更新并保留来源记录号。
- `page_count` 是该版本可预览的总页数，结构化记录为 `0`。详情的「阅读原文」默认打开当前版本第 1 页。搜索定位复用命中的版本和页码，翻页时保持同一版本。
- 平台删除文件型文献时，后端按绑定路径和当前版本的内容核对原件。Windows 确认接收原件后，文献和全部版本一起进入平台回收站。原件在核对时发现不同内容、确认版本过期或 Windows 回收失败时返回错误并保留有效记录。批量行记录仅回收选中的一条，保留 CSV 或模板 TXT 及其他记录。
- 用户在资源管理器删除受管原件后，启动或刷新时由后端确认文件确实缺失，再整篇回收。目录掉线、无权限或扫描失败时保留记录。回收后从列表、搜索、统计、关联图和推荐引用中移除；历史版不会自动成为最新版。
- 平台恢复时，从保存的最新快照还原缺失的源文件，并恢复全部可查看版本和当前索引。原路径已有相同内容时直接重新关联，有其他内容时返回 409 并保留原路径内容。结构化行记录只恢复库内数据。在回收状态下通过 `/papers/{paper_id}` 及其原件、历史、预览路径访问该文献，返回 404。

## 解析与索引的正文交接

解析端按文献版本交接 `paper_id`、`version` 和 `text_segments`。每个片段包含正文 `text`、页码 `page` 和命中位置 `location`。详情返回当前版本的这组字段；后端索引可调用 `Database.text_handoff(paper_id, version)` 读取指定版本。无正文时 `text_segments` 为空数组。

检索和检索导出通过 `Database.search_records()` 在同一个 SQLite 读事务中读取有效文献的当前版本、最新元数据及对应正文片段。编辑、切版、回收或恢复提交后，下一次请求读取新状态。统计同样按有效文献计算，每篇计一次。

```json
{
  "paper_id": 17,
  "version": 2,
  "text_segments": [
    {"text": "这一页的正文", "page": 8, "location": {"kind": "pdf_page", "number": 8}}
  ]
}
```

| 来源 | `location.kind` | `location.number` | `page` |
| --- | --- | --- | --- |
| PDF | `pdf_page` | 原页序号 | 原页序号 |
| PPT、PPTX | `slide` | 幻灯片序号 | 幻灯片序号 |
| DOC、DOCX、普通 TXT、MD | `preview_page` | 对应版本的固定预览页序号 | 同一预览页序号 |
| CSV、模板 TXT | `record` | 来源文件中的记录号 | `null` |

页、幻灯片和记录都从 1 起算。索引保留命中片段的版本和位置。搜索返回可预览的命中时，`preview_url` 指向该版本及对应页。批量记录按记录号定位。

现有合成样本可直接用于索引联调。测试加载时可将缺失的 `version` 视为 1，缺失的 `location` 视为 `null`。命中跳页使用附有对应版本预览的真实文件验收。

## 搜索与结果导出

`GET /search` 支持以下查询参数。所有字段都可省略；没有文本时仅按筛选条件列出文献。

| 参数 | 含义 |
| --- | --- |
| q | 搜索语句，例如“好像讲过按词反查文章” |
| mode | `fuzzy`（默认）允许部分词和扩展词命中；`exact` 要求全部原查询词命中 |
| keyword、author | 完整关键词、完整作者名，各传一个值 |
| year_from、year_to | 含两端的年份范围，可单独传入；下限大于上限返回 422 |
| page、page_size | 分页参数 |

文本检索和结构化筛选同时生效。按相关性降序，同分按 paper_id 升序。默认只检索有效文献的当前版本，每篇返回一次。snippet 是最佳命中原句，matched_terms 供界面高亮。location.kind 可为 pdf_page（原页）、slide（第几张）、preview_page（固定预览页）或 record（批量记录号）；number 从 1 开始。page 保留页或幻灯片序号，批量记录为 null。仅命中元数据且无正文或记录位置时，location 和 page 均为 null。按命中的 version 打开预览，可避免文档更新后跳错页。无匹配返回 200 和空列表。

**请求示例**　`GET /api/v1/search?q=按词反查文章&mode=fuzzy&year_from=2024`

```json
{
  "items": [
    {
      "paper_id": 17,
      "title": "信息检索课件",
      "authors": ["陈老师"],
      "year": 2025,
      "score": 2.8,
      "matched_terms": ["倒排索引"],
      "snippet": "倒排索引可以根据一个词找到包含它的文献。",
      "version": 2,
      "page": 8,
      "location": {"kind":"pdf_page","number":8},
      "preview_url": "/api/v1/papers/17/versions/2/preview?page=8"
    }
  ],
  "total": 1,
  "page": 1,
  "page_size": 20
}
```

`GET /search/export` 接受相同的检索和筛选条件，导出全部匹配记录。返回 UTF-8 CSV 和下载文件名，列为 paper_id、title、authors、year、keywords、abstract、score。abstract 为保存的文献摘要，缺失时 CSV 单元格留空。只导出当前版；snippet 属于本次搜索结果。

两页 PDF 跳转与全量导出的复现请求见 [第一阶段搜索验收](stage-1-search.md)。

## 关联图与统计

| 方法与路径 | 约定 |
| --- | --- |
| GET /papers/{paper_id}/related | 返回所选文献及有共同关键词的邻居。limit 默认 10，上限 50，按共同关键词数降序，同分按编号升序 |
| GET /stats | 返回下例三个数组。关键词和作者按数量降序，年份按升序；未知年份不参加年度趋势统计 |
| GET /stats/export | 下载全部统计项，UTF-8 CSV 三列为 metric、label、count；metric 对应下例三个数组名 |

关联图的 nodes 可直接作为节点，edges 中的 shared_keywords 可作为关联理由。没有邻居时仅返回中心节点和空边数组。

```json
{
  "nodes": [{"paper_id":17,"title":"信息检索课件"},{"paper_id":21,"title":"倒排表基础"}],
  "edges": [{"source":17,"target":21,"weight":1,"shared_keywords":["倒排索引"]}]
}
```

```json
{
  "hot_keywords": [{"keyword":"倒排索引","count":2}],
  "authors": [{"author":"陈老师","count":1}],
  "yearly": [{"year":2025,"count":1}]
}
```

## 检索性能对比

`POST /benchmarks/search` 在独立的至少 10,000 条模拟记录上运行同一组精确查询。顺序扫描逐篇检查，倒排检索按词查编号。二者使用相同分词与筛选条件，校验完整编号集合一致后计算加速比。统计页展示一张表，索引构建耗时单列。下例仅说明响应格式。

```json
{
  "document_count": 10000, "index_build_ms": 180.0,
  "items": [
    {"query":"队列","matches":42,"same_ids":true,"scan_ms":8.0,"index_ms":0.5,"speedup":16.0}
  ]
}
```

时间单位为毫秒；speedup 等于 scan_ms 除以 index_ms。集合不一致或索引查询计时为零时，speedup 返回 null。测试数据与个人库隔离。

## 领域动态

`GET /recommendations` 读取上次成功刷新的缓存。`POST /recommendations/refresh` 无需请求体，拉取配置的 RSS 订阅源并在本机用有效文献当前版本的关键词匹配标题和摘要。匹配前统一 Unicode 形式、大小写和空白，按子串匹配。同一文章链接合并命中关键词和关联文献，优先保留发布日期较新的命中条目，时间相同则按订阅配置和条目出现顺序保留。链接去重忽略片段、主机大小写和默认端口，保留路径和查询参数。

结果依次按命中关键词数量降序、发布日期降序、文章链接升序排列，未知日期在同命中数的有日期项之后。两个接口最多返回 20 条，相关文献按 `paper_id` 升序。首次读取没有缓存时，`updated_at` 为 `null`，`items` 为空。

```json
{
  "updated_at": "2026-12-09T08:00:00Z",
  "items": [
    {
      "title": "An introduction to inverted indexes",
      "url": "https://example.org/articles/inverted-indexes",
      "source": "示例订阅源",
      "published_at": "2026-12-08T10:00:00Z",
      "matched_keywords": ["倒排索引"],
      "related_papers": [{"paper_id":17,"title":"信息检索课件"}]
    }
  ]
}
```

发布日期未知时 `published_at` 为 `null`。任一订阅源拉取或解析失败时，刷新返回 503 和错误码 `feed_unavailable`，最后成功的缓存和时间保持不变。读取缓存时会校验文献仍有效、关键词仍匹配，移除已回收的引用和无关联的文章。前端收到刷新失败后可以调用 `GET /recommendations` 读取这份缓存。订阅配置、可复制的请求和实测响应见 [第三阶段 RSS 验收](stage-3-rss.md)。
