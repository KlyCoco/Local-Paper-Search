# 本地文献管理系统 API

本页约定 Vue 前端与 FastAPI 后端的首版接口，供开发和联调使用。以下示例是预期行为，当前提交只建立目录和接口契约。

## 公共约定

- 所有路径相对于 `/api/v1`。字段使用 snake_case，JSON 和文本使用 UTF-8。
- 文献使用稳定的正整数 `paper_id`。作者和关键词始终为字符串数组；未知年份、页码和原文链接用 `null`。
- 列表从 `page=1` 开始，`page_size` 默认 20，上限 100。分页响应包含 `items`、`total`、`page`、`page_size`；`total` 是分页前的记录数。
- 参数错误返回 422，文献或原件不存在返回 404。JSON 错误格式统一为 `{"error":{"code":"paper_not_found","message":"文献不存在"}}`。界面可直接显示 message。

## 文献导入与管理

| 方法与路径 | 请求 | 成功响应 |
| --- | --- | --- |
| POST /papers/import | multipart/form-data，多选文件重复使用字段 `files` | 200，导入批次结果，见下例 |
| GET /papers | page、page_size | 200，分页的文献记录 |
| GET /papers/{paper_id} | 路径编号 | 200，一条文献记录 |
| PATCH /papers/{paper_id} | JSON，支持 title、authors、year、keywords、abstract；仅传要修改的字段 | 200，更新后的完整记录 |
| GET /papers/{paper_id}/file | 路径编号 | 200，原文件二进制和文件名；无原件返回 404 |

**文献记录示例**

```json
{
  "paper_id": 17,
  "title": "信息检索课件",
  "authors": ["陈老师"],
  "year": 2025,
  "keywords": ["信息检索", "倒排索引"],
  "abstract": "介绍如何根据词查找文献。",
  "source_name": "信息检索课件.pdf",
  "text_status": "ready",
  "file_url": "/api/v1/papers/17/file"
}
```

- CSV 一行一条记录，表头为 `title,authors,year,keywords,abstract`；title 必填，authors 和 keywords 单元格内用半角分号分隔。CSV 条目的 file_url 为 null。
- TXT 约定支持同名字段模板，每行写作 `字段名=值`，一个空行分隔记录；没有模板字段的 TXT 和普通 MD 按一文件一篇导入。
- 文本 PDF 按页、PPTX 按幻灯片保存正文；页码从 1 开始。DOCX、TXT 和 MD 使用段落，页码为 null。内部统一为 `{"text":"按词反查文献","page":8}` 这样的正文片段。
- 旧版 DOC、PPT 和无可提取文字的扫描件保存原件及元数据，text_status 为 `metadata_only`；可用标题和关键词检索。提取到正文时为 `ready`。
- 重复上传相同内容时跳过，返回已有编号。浏览器上传不依赖原始绝对路径；同名但内容不同的原件作为新文件导入。编辑元数据后，下一次搜索和统计应反映更新。
- 批量导入逐条报告；个别文件或行失败时保留其他成功项。row 是 CSV 数据行或 TXT 模板记录的序号，从 1 开始，普通文档为 null。每项 status 为 imported、skipped 或 failed，失败时 paper_id 为 null，message 说明原因。

```json
{
  "imported": 1,
  "skipped": 0,
  "failed": 0,
  "items": [
    {"source_name":"信息检索课件.pdf","row":null,"status":"imported","paper_id":17,"message":"已导入"}
  ]
}
```

## 搜索与结果导出

`GET /search` 支持以下查询参数。所有字段都可省略；没有文本时仅按筛选条件列出文献。

| 参数 | 含义 |
| --- | --- |
| q | 搜索语句，例如“好像讲过按词反查文章” |
| mode | `fuzzy`（默认）允许部分词和扩展词命中；`exact` 要求全部原查询词命中 |
| keyword、author | 完整关键词、完整作者名，各传一个值 |
| year_from、year_to | 含两端的年份范围，可单独传入；下限大于上限返回 422 |
| page、page_size | 分页参数 |

文本检索和结构化筛选同时生效。按相关性降序，同分按 paper_id 升序。每篇文献只返回一次，snippet 和 page 指向最佳命中片段；只命中元数据时 page 为 null。无匹配返回 200 和空列表。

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
      "page": 8
    }
  ],
  "total": 1,
  "page": 1,
  "page_size": 20
}
```

`GET /search/export` 接受相同的检索和筛选条件，导出全部匹配记录。返回 UTF-8 CSV 和下载文件名，列为 paper_id、title、authors、year、keywords、score。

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

## 领域动态

`GET /recommendations` 读取上次缓存。`POST /recommendations/refresh` 拉取订阅源并在本机用文献关键词匹配标题和摘要，按文章链接去重。两个接口均返回下列结构；items 默认最多 20 条。首次读取没有缓存时，updated_at 为 null，items 为空。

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

发布日期未知时 published_at 为 null。刷新遇到网络故障返回 503 和错误码 `feed_unavailable`；保留上次成功缓存，前端继续显示原列表和最后更新时间。
