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
| GET /folders/selected | 无 | 200，返回数据库保存的最近选中目录，尚未绑定时返回空对象 |
| GET /folders/{folder_id}/files | 已绑定的目录编号 | 200，返回 items，每项含 relative_path、status、version、last_error |
| POST /papers/import | JSON，见下例；结构化 CSV、TXT 也可用 multipart 的 files 字段批量上传 | 200，返回逐项结果 |
| POST /imports/progress | JSON 目录选中路径；或 multipart `folder_id` 加 `files` | 200，NDJSON 流返回当前处理文件、已完成文件数、逐项计数及最终批次结果 |
| GET /imports | page、page_size，可选 folder_id | 200，分页返回导入批次，最近在前。每批含 batch_id、started_at、folder_id、五个结果计数及逐项结果 |
| POST /folders/{folder_id}/sync | 用户点击“同步目录”时调用 | 200，返回 versioned、trashed、failed 及 failures。每个解析失败项包含 paper_id、source_name、source_path、保留的 version 和 message；目录不可访问返回 503，保留上一次状态 |

**选择受管理原件**

```json
{"folder_id":1,"relative_paths":["课程/信息检索课件.pdf"]}
```

- 跨父子绑定目录按原件规范路径复用文件型文献。旧库共享原件的 ID 与历史继续保留，删除最后一个有效引用时才核对并回收磁盘文件。首次入库为 V1；与当前版内容一致时跳过，内容变化后再次导入或同步时追加版本。不同路径的同名文件各自建档。每版保存原件快照、提取文本和定位信息；新版本解析成功后一起切换当前版本与索引，失败时仍可使用旧版。
- CSV 每条数据记录对应一篇文献，表头为 `title,authors,year,keywords,abstract`，title 必填，authors 和 keywords 单元格内用半角分号分隔。TXT 模板首个非空行以已知字段开头，每行写 `字段名=值`，记录间留空行；普通 TXT 按文件型文献处理。批量记录保存来源和从 1 起算的记录号，CSV 表头、空行和带引号的字段内换行不占用记录号。同格式、字节相同的批次再次导入时跳过已有记录。批量文件是导入载体，行记录的编辑、删除和恢复在库内进行。浏览器直接上传仅用于这种结构化导入，上传记录的 `source_path` 为 `null`。
- 文本 PDF 按原页提取，扫描 PDF 的图像页经 OCR 后可检索。PPT/PPTX 按幻灯片提取，旧版 PPT 先转换；DOC/DOCX 生成固定分页预览，普通 TXT、MD 按预览分页。索引和预览共用该版本的页序。缺少转换器、OCR 失败等情况在逐项结果中显示具体原因。
- PDF 导入会尝试从文档属性和首页文字提取标题、作者、年份、摘要及作者关键词。标题缺失时沿用文件名。没有可靠依据的作者和年份留空。重复导入内容未变的 PDF 也会尝试补录。补录不增加原件版本，逐项结果仍为 `skipped`，实际补录时另返回 `metadata_updated: true` 和说明。年份不使用 PDF 创建或修改日期。
- PDF 原文缺少关键词时，使用本地算法从标题与摘要提取短语。首页署名或同一 arXiv 版本的官方记录可补全确认为子集的非人工作者名单。年份优先采用明确的 XMP 或首页发表说明，只有预印本版次日期时会明确标记其含义。
- 受管 CSV 和模板 TXT 按规范路径、逻辑行号及原始字段指纹核对。旧行未变时跳过并保留手工字段，末尾追加按新行建档，同名或相同内容出现在两个行号时各有独立 ID。修改、重排或无法确认的行逐项报告冲突。末尾缺行返回 retained、missing_rows 和 retained_paper_ids，原记录保持原状态。仅上传字节且未绑定源路径的批次按整文件内容去重。搜索导出 CSV 的 paper_id、score 列可直接随文件导回。
- 每项 status 为 imported、versioned、skipped、retained 或 failed。批次返回五个同名计数，retained 按缺失行关联的文献篇数计算。row 为批量记录号，普通文件或尚未定位到记录的载体错误为 null。失败项通过 `message` 给出原因，`paper_id` 和 `version` 为 null；个别文件或记录失败时保留其余成功项。
- 目录条目按 SQLite 当前有效版本和原件 SHA-256 判定，`status` 为 `imported`、`not_imported`、`needs_update`、`partial`、`failed`、`duplicate`、`trashed` 或 `unavailable`。`version` 为已入库版本号，无有效版本时为 `null`。当前内容部分行成功、部分失败或缺行保留时，状态为 `partial`，`last_error` 给出第一条失败或保留说明。原件内容修改后，旧版仍可从已入库文献列表打开。
- 手动批量导入逐文件写入 SQLite 导入历史，浏览器刷新和服务重启后可继续查询。功能上线前未记录的导入尝试无法从版本记录追溯，已有文献的入库状态和版本照常查询。
- 进度流中的 `total`、`done` 按文件计数，`imported`、`versioned`、`skipped`、`failed` 按导入结果计数，retained 按篇计数。每个文件完成事件携带该文件的 items，最后的 result 和持久化历史包含全部逐项说明。拖拽将文件复制到绑定目录，单文件上限 64 MiB。该入口对内容与现有有效版本完全相同的独立原件跳过重复入库。目录已有同名且内容不同的文件时，新副本会加序号。文件全部导入失败时清理本次新建且内容仍相符的副本，已有文件和部分成功的载体保留。原路径内容变化仍沿用版本机制。
- 同步检查已入库的有效文件型文献。原件内容变化并成功解析时追加一版，确认缺失时整篇回收。解析失败保留当前版并记录原因。绑定目录不可访问或扫描失败时返回 503，保留同步前的状态。新增文件通过导入登记，批量记录始终在库内维护。

```json
{
  "imported": 0, "versioned": 1, "skipped": 0, "failed": 0, "retained": 0,
  "items": [
    {"source_name":"信息检索课件.pdf","row":null,"status":"versioned","paper_id":17,"version":2,"message":"已保存 V2"}
  ]
}
```

## 文献、历史版本与回收站

| 方法与路径 | 请求或行为 | 成功响应 |
| --- | --- | --- |
| GET /papers | page、page_size；可选 q（标题、作者或文件名子串）和 kind（file 或 record） | 200，分页列出有效文献，每篇只显示当前版。`has_preview` 表示能否打开当前版本预览 |
| GET /papers（统计下钻） | 可选 `keyword`、`related_keyword`、`author`、`year`、`file_type`。两个关键词参数按统计口径规范化并取交集，作者精确匹配，文件类型使用 `/stats` 返回的类型标签 | 200，复用文献列表分页和返回格式 |
| GET /papers/{paper_id} | 详情；source_path 供用户核对删除目标 | 200，当前记录，附当前版本的 `text_segments` |
| POST /papers/metadata/backfill | 可选 `paper_ids` 数组，可选 `external` 布尔值 | 200，按库内当前 PDF 快照批量补全，返回 `updated`、`unchanged`、`failed` 和逐项说明 |
| POST /papers/batch/keywords | JSON 含 `paper_ids` 和 `keywords` | 向选中记录追加标签，保留原拼写、原顺序和其他字段。新增标签沿用手工元数据保护 |
| POST /papers/batch/trash | JSON 含 `items`，每项必须提供 `paper_id` 与确认时的 `expected_version` | 逐篇执行单篇回收的版本、共享原件、内容与系统回收站检查 |
| PATCH /papers/{paper_id} | JSON，可修改 title、authors、year、keywords、abstract | 200，更新后的文献记录；同步刷新搜索和统计 |
| GET /papers/{paper_id}/file | 获取当前版原件 | 200，二进制和文件名；批量行记录无独立原件时返回 404 |
| GET /papers/{paper_id}/versions | 查看历史，最新在前 | 200，items 含 version、created_at、is_current、file_url、page_count |
| GET /papers/{paper_id}/versions/{version}/file | 读取指定版本的快照 | 200，下载该版本原件 |
| GET /papers/{paper_id}/versions/{version}/preview | 查询参数 page，从 1 起算，默认 1 | 200，指定页或幻灯片的 `image/png` 预览；越界返回 422 |
| DELETE /papers/{paper_id} | 界面先显示源路径并确认；可通过查询参数 `expected_version` 传入确认时的版本 | 204，移入回收站；重复删除已回收的同一编号也返回 204 |
| GET /trash | page、page_size | 200，分页返回已回收记录，含 paper_id、title、deleted_at、version_count |
| POST /trash/{paper_id}/restore | 恢复整篇及历史版本 | 200，恢复后的当前记录；原路径被其他文件占用返回 409 |

**文献列表单项示例**（示例中的 `source_path` 已简写为相对路径，实际值取决于本机原件位置。）

```json
{
  "paper_id": 17, "title": "信息检索课件", "authors": ["陈老师"], "year": 2025,
  "keywords": ["信息检索", "倒排索引"], "abstract": "介绍如何根据词查找文献。",
  "source_name": "信息检索课件.pdf", "source_path": "示例资料/课程/信息检索课件.pdf",
  "version": 2, "version_count": 2, "page_count": 12, "text_status": "ready", "file_url": "/api/v1/papers/17/file"
}
```

- 两个批量接口每次接收 1 至 100 个互异编号。合法批次返回 HTTP 200，按请求顺序返回 `items`。逐篇结果含 `paper_id`、`status`（`success`、`skipped` 或 `failed`）与 `message`，失败项另含 `code`。每篇独立提交，失败项可单独重试。回收成功或跳过时，`original_action` 分别说明原件已进系统回收站（`recycled`）、共享原件仍在（`kept_shared`）、仅回收结构化记录（`record_only`）或原已回收（`already_trashed`）。重试仍提交原确认版本。
- 标签以 Unicode NFKC、大小写折叠和连续空白合并后的整词比较。关键词筛选、关联和统计均按篇去重，统计及其 CSV 采用出现篇数最多的拼写，同票时取字典序最小的拼写。
- PATCH 只更新请求中提供的字段。`year` 用 `null` 清空，作者和关键词用空数组清空，摘要用空字符串清空。元数据编辑沿用当前版本号，结构化行的正文片段随元数据更新并保留来源记录号。
- 详情的 `metadata_sources` 以字段名为键，值含 `kind` 和 `detail`。`kind` 可为 `original`、`generated`、`manual`、`external`、`filename` 或 `legacy`。批量补全读取保存的原件快照，不创建版本。人工填写及人工主动清空的字段保留。`external` 启用时，只向 arXiv 请求原件中明确标注的版本编号，并核对论文标题。
- `page_count` 是该版本可预览的总页数，结构化记录为 `0`。详情的「阅读原文」默认打开当前版本第 1 页。搜索定位复用命中的版本和页码，翻页时保持同一版本。
- 删除文件型文献前会检查其他有效引用。共用原件时仅将所选文献和历史版本移入平台回收站。删除最后一个有效引用时核对路径及当前版本内容，由 Windows 回收原件。原件在核对时发现不同内容、确认版本过期或 Windows 回收失败时返回错误并保留有效记录。批量行记录仅回收选中的一条，保留 CSV 或模板 TXT 及其他记录。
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
| GET /stats | 返回总量 `total`、文件类型分布 `file_types`、关键词共现 `keyword_network` 及下例三个数组。关键词和作者按数量降序，年份按升序；未知年份不参加年度趋势统计 |
| GET /stats/export | 下载全部统计项，UTF-8 CSV 三列为 metric、label、count；metric 对应下例三个数组名 |

关联图的 nodes 可直接作为节点，edges 中的 shared_keywords 可作为关联理由。没有邻居时仅返回中心节点和空边数组。

统计共现网络从最常出现的 24 个关键词中选取共现次数最高的 60 条边及其端点。`keyword_network.nodes` 的元素与 `hot_keywords` 同形，`keyword_network.links` 的元素含 `source`、`target`（关键词）和 `count`（同时包含两词的有效文献数）。同一篇文献对每个词和每对词分别计一次。

`keyword_sources` 以关键词为键，给出按来源分组的覆盖篇数，区分原文、自动提取、人工保存与来源未知。对于自动提取或来源未知的旧记录，统计可采用现有首页文本中明确标出的关键词栏。`intake_yearly` 按当前有效文献最早版本的创建年份计数，`yearly` 仍按发表年份计数。`topic_trend` 提供两个发表时段的关键词覆盖篇数和各时段总篇数，或返回样本不足及无显著变化的原因。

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
  "document_count": 10000, "index_build_ms": 180.0, "repetitions": 7,
  "items": [
    {"query":"队列","matches":42,"same_ids":true,"scan_ms":8.0,"index_ms":0.5,"speedup":16.0}
  ]
}
```

时间单位为毫秒；speedup 等于 scan_ms 除以 index_ms。集合不一致或索引查询计时为零时，speedup 返回 null。测试数据与个人库隔离。

## 领域动态

| 方法与路径 | 请求 | 成功响应 |
| --- | --- | --- |
| GET /recommendations | 无 | 200，返回当前订阅缓存和按本地文献重新计算的推荐 |
| POST /recommendations/fetch | 无 | 200，真实请求所有启用频道并返回逐频道结果，见下方状态说明 |
| POST /recommendations/feeds/check | JSON，含 url、可选 name、platform、channel | 200，真实请求并解析订阅，返回条目数、样例标题和建议的平台/频道；地址无效或不含订阅条目返回 422 |
| GET /recommendations/settings | 无 | 200，返回订阅、自动提取兴趣、手动兴趣和平台/频道计数 |
| PUT /recommendations/settings | JSON `{"interests":[],"feeds":[…]}` | 200，保存设置；仅启用频道参与刷新和候选计数 |
| PUT /recommendations/favorite | JSON `{"url":"…","enabled":true}` | 204，切换订阅条目收藏 |

`PUT /recommendations/settings` 的每个频道包含 `url`、`name`、`platform`、`channel` 和 `enabled`。自定义地址须先经 `/recommendations/feeds/check` 真实联网验证，失败时不保存。停用频道不会删除其已缓存条目，但停用期间不参与刷新、候选计数和推荐；重新启用后可直接读取保留的缓存，无需再次联网。

`GET /recommendations` 的 `mode` 为 `personalized`（存在本地文献或手动兴趣）或 `latest`。响应包含 `items`（最多 20 条个性化推荐）、`latest_items`（最多 20 条最新文献）、`favorites`、`fetched_count`、`candidate_count`、`feed_counts`、`feeds`、`feed_summary` 和 `last_fetch`。`candidate_count` 只统计当前启用频道的有效缓存条目；`feed_summary` 分别给出平台数、频道数和启用频道数。首次读取没有缓存时，`updated_at` 为 `null`，列表为空；前端在存在启用频道时会自动发起一次真实刷新。

`POST /recommendations/fetch` 并发请求所有启用频道，先用稳定标识去重，再与现有缓存合并并保存。每次返回 `attempted_at`、`updated_at`、`status`、`feed_total`、`feed_ok`、`feed_failed`、`feeds`、`new_count`、`candidate_count`、`error` 和 `from_cache`。

| 状态 | 含义 |
| --- | --- |
| `success` | 所有频道请求并解析成功。`updated_at` 更新；`new_count` 可为 0，零新增不是失败 |
| `partial` | 至少一个频道成功，成功数据已去重合并并保存，失败频道保留原缓存；`updated_at` 更新，`feeds` 逐项给出失败原因 |
| `failed` | 所有启用频道均失败。不写入新数据，保留上次成功缓存及原 `updated_at`，`from_cache` 表示是否仍有可展示缓存 |
| `no_feeds` | 没有启用频道，不发起网络请求；已有缓存仍可读取 |

`POST /recommendations/refresh` 保留为兼容入口，内部复用 fetch；全部失败时仍返回 503 `feed_unavailable`，并附带 `no_enabled_feeds` 或 `no_new_items` 标记。新页面使用分步的 `/fetch` 与 `/recommendations`，以便在排名阶段单独显示进度。

`POST /arxiv/import` 下载原始 PDF 后走现有导入流程，使用最近绑定的目录并记录批次。

`POST /arxiv/download` 接受 `{"identifier":"1810.04805"}`，也可传入带 `vN` 的编号或 arXiv 官方摘要页/PDF 链接。成功时返回原始 PDF 和 UTF-8 下载文件名。标题取自 arXiv 元数据，清理文件名字符并截断过长标题，末尾保留请求编号。标题不可用时使用编号。编号无效返回 422，PDF 获取失败返回 404 或 502。

下载元数据按 PDF 的 SHA-256 保存在本地。随后从绑定目录导入该文件时，标题、作者和摘要可与同一份 PDF 关联，文件重命名仍可匹配；来源文件名、库内版本号和原始 PDF 字节照常保存。匹配时文献详情附有 `arxiv` 元数据，版本列表可返回 `arxiv_id`。其中 `doi` 为上游提供的 DOI（可缺省），`arxiv_doi` 为 arXiv DOI。已存在的手工元数据不会因重新导入而被覆盖。

默认订阅 arXiv 的 `cs.IR`、`cs.CL`、`cs.LG`、`stat.ML` 四个频道。`PAPER_SEARCH_RSS_FEEDS` 只在数据库尚未保存订阅设置时提供初始配置。

| 条目字段 | 说明 |
| --- | --- |
| `title`、`url`、`source` | 标题、来源原文 HTTP(S) 链接、订阅平台名称 |
| `channel`、`feed_url` | 条目所属频道显示名和订阅地址 |
| `authors`、`categories` | 作者和研究分类字符串数组，来源未提供时为空 |
| `abstract`、`published_at` | 摘要缺失时为空字符串，发布日期未知时为 `null`。arXiv RSS 日期表示公告日期，跨分类公告和修订也可能产生新的公告日期 |
| `relevance`、`reason` | 0 至 1 的余弦相似度及由实际匹配生成的推荐理由。空库或最新视图为 `null` |
| `match_source` | `local_paper`、`interest` 或 `latest`，说明本次推荐主要命中的画像 |
| `matched_keywords`、`related_papers` | 最多 5 个匹配关键词或共现词、最多 3 条有效的本地关联文献（`paper_id`、`title`），关联文献按相似度降序，同分按编号升序 |
| `related_evidence` | 每条关联文献的实际相似度和共同关键词，用于详情页证据 |
| `evidence` | 命中画像、共享文本特征数量及权重最高的特征词；最新视图为 `null` |

个性化模式复用检索分词器和字段权重，对本地有效文献的标题、摘要及关键词，以及手动兴趣，与订阅条目的标题及摘要统一计算 TF-IDF。推荐分数取与任一画像的最高余弦相似度，低于 0.08 的条目和与库内标题完全相同的条目不返回。按分数降序，同分按发布日期降序、链接升序排序。空库且无手动兴趣时按日期和链接展示最新订阅，未知日期排在有日期的条目之后。修改兴趣或启停频道后，下一次读取即重新计算。

同一 arXiv 编号的版本链接、摘要页和 PDF 链接合并，原文链接统一指向 arXiv 摘要页。其他来源按链接去重，忽略片段、主机大小写和默认端口，保留路径和查询参数。重复时优先保留日期较新的记录，同日期沿用订阅配置和条目出现顺序。`new_count` 是本次去重后相较完整缓存新增的论文数，零新增表示请求与解析成功但没有新条目。

只有至少一个频道成功时，刷新才更新候选缓存和 `updated_at`；失败频道不会清空其旧条目。候选缓存位于本机 SQLite，读取、搜索和推荐均无需访问网络。库内导入、编辑、回收或恢复后均按最新元数据处理；导入某篇候选论文后，它会从个性化推荐中排除，并作为本地文献参与其余条目的相似度计算。订阅配置和验收步骤见 [第三阶段 RSS 验收](stage-3-rss.md)。
