# 第三阶段 RSS 推荐与正式基准接口验收

验收基线为 GitHub `main` 的 `65ee5b9`。RSS 样本由本机 HTTP 服务提供，正式 FastAPI 服务使用临时 SQLite 库。基准接口单独读取 `data/generated/papers_10000.json`。

## 配置并启动

把订阅配置存为 UTF-8 JSON 数组，例如 `data/rss-feeds.json`。每项填写 RSS 地址，`name` 可省略，默认使用订阅频道标题，再回退到域名。示例地址对应仓库里的两个固定样本。[RSS 2.0 订阅格式](https://www.rssboard.org/rss-specification)

```json
[
  {"url": "http://127.0.0.1:8765/library.xml"},
  {"url": "http://127.0.0.1:8765/partner.xml", "name": "研究合作源"}
]
```

在一个 PowerShell 终端启动样本源。在另一个终端设置配置路径并启动后端。日常使用可将地址换成自己的 HTTP(S) RSS 订阅源。后端每次刷新时读取配置文件。

```powershell
python -m http.server 8765 --bind 127.0.0.1 --directory backend/tests/fixtures/rss
```

```powershell
$libraryPython = '.\.venv\Scripts\python.exe'
& $libraryPython -m pip install -r backend/requirements.txt
$env:PAPER_SEARCH_RSS_FEEDS = (Resolve-Path 'data/rss-feeds.json').Path
# 手动联调用独立库
$env:PAPER_SEARCH_DB = Join-Path (Get-Location) 'data/rss-demo/library.sqlite3'
& $libraryPython -m uvicorn paper_search.main:app --app-dir backend/src --host 127.0.0.1 --port 8000
```

## 可复制的 HTTP 请求

在库中导入带有对应关键词的文献即可看到匹配项。下面三个请求均无需请求体。关闭样本源后再次刷新可复现 HTTP 503。

```powershell
$base = 'http://127.0.0.1:8000/api/v1'
curl.exe -i "$base/recommendations"
curl.exe -i -X POST "$base/recommendations/refresh"
curl.exe -i -X POST "$base/benchmarks/search"
```

全流程用下面的命令复现。脚本自动启动独立的 RSS 样本服务与后端，导入两条文献，测试部分订阅源断线和后端重启，并打印实际请求及响应。

```powershell
$env:PYTHONPATH = 'backend/src'
.\.venv\Scripts\python.exe -X utf8 backend/tests/stage3_smoke.py
```

## RSS 实测响应

首次 `GET /api/v1/recommendations`，HTTP 200。

```json
{"updated_at":null,"items":[]}
```

首次 `POST /api/v1/recommendations/refresh`，HTTP 200。两个订阅源指向同一篇文章的条目被合并，另一篇文章的发布日期为 `null`。

```json
{
  "updated_at": "2026-12-09T06:09:43.289Z",
  "items": [
    {
      "title": "学习排序与倒排索引",
      "url": "https://example.org/articles/indexing",
      "source": "研究合作源",
      "published_at": "2026-12-08T10:00:00Z",
      "matched_keywords": ["Vector Search", "倒排索引", "学习排序"],
      "related_papers": [{"paper_id":1,"title":"检索方法"},{"paper_id":2,"title":"排序方法"}]
    },
    {
      "title": "排序方法短讯",
      "url": "https://example.org/articles/ranking",
      "source": "图书馆研究通讯",
      "published_at": null,
      "matched_keywords": ["学习排序"],
      "related_papers": [{"paper_id":2,"title":"排序方法"}]
    }
  ]
}
```

调用 `DELETE /api/v1/papers/2` 后，缓存查询和后续成功刷新都只返回第一篇推荐及文献 1。随后让一个订阅源断开连接，`POST /api/v1/recommendations/refresh` 返回 HTTP 503。

```json
{"error":{"code":"feed_unavailable","message":"RSS 订阅源连接或解析失败"}}
```

断线后与服务重启后的 `GET /api/v1/recommendations` 均返回同一份成功结果和同一 `updated_at`。

```json
{
  "updated_at": "2026-12-09T06:09:43.409Z",
  "items": [
    {
      "title": "学习排序与倒排索引",
      "url": "https://example.org/articles/indexing",
      "source": "研究合作源",
      "published_at": "2026-12-08T10:00:00Z",
      "matched_keywords": ["Vector Search", "倒排索引"],
      "related_papers": [{"paper_id":1,"title":"检索方法"}]
    }
  ]
}
```

## 正式基准接口实测与前端交接

`POST /api/v1/benchmarks/search` 返回 HTTP 200，`document_count` 为 **10,000**，本次 `index_build_ms` 为 **10249.2203**。接口调用前后已核对临时个人文献库的记录和数据集的 SHA-256。

| `query` | `matches` | `same_ids` | `scan_ms` | `index_ms` | `speedup` |
| --- | ---: | --- | ---: | ---: | ---: |
| 队列 | 1665 | `true` | 2.1141 | 0.5690 | 3.72 |
| 倒排索引 查询延迟 | 1668 | `true` | 1.4547 | 0.9736 | 1.49 |
| 关键词共现（作者=江言之，2024–2025） | 148 | `true` | 1.4266 | 0.7134 | 2.00 |
| no_unique_term_917284 | 0 | `true` | 1.2347 | 0.0045 | 274.38 |

前三个接口可沿用前端的 `requestJson`。基准表每行用 `same_ids` 表示命中集合是否一致。RSS 初始状态按 `updated_at: null` 和空数组显示，发布日期可能为 `null`。刷新收到 `feed_unavailable` 时保留上次成功的显示状态，或重新 GET 缓存以更新已回收文献的可见状态。前端智能体已核对实测响应与现有基准表字段兼容。

```js
const cached = await requestJson('/recommendations')
const refreshed = await requestJson('/recommendations/refresh', { method: 'POST' })
const benchmark = await requestJson('/benchmarks/search', { method: 'POST' })
```
