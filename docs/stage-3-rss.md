# RSS 推荐验收

## 默认订阅与代理

默认从 arXiv 获取信息检索、计算语言学、机器学习和统计机器学习四个方向的公告。空库首次打开「RSS 推荐」会自动拉取。遇到无公告日且本地尚无缓存，会从 arXiv 官方 Atom 接口获取最近投稿。点击「刷新推荐」可手动重试。[arXiv RSS 说明](https://info.arxiv.org/help/rss.html) · [arXiv Atom 接口](https://info.arxiv.org/help/api/user-manual.html)

后端沿用 Python 的 HTTP(S) 代理设置。在 Windows 下可从启动终端继承 `HTTPS_PROXY`、`HTTP_PROXY`、`NO_PROXY`，未指定代理环境变量时可由 urllib 读取 Windows 静态代理。若代理需要排除本机地址，可将 `localhost,127.0.0.1` 加入已有的 `NO_PROXY`。每次连接或读取的套接字超时为 8 秒，单个响应最大 5 MiB。网络或订阅解析失败时，可继续读取上次缓存。

使用自定义订阅时，将以下结构存为 UTF-8 JSON 数组，设置 `PAPER_SEARCH_RSS_FEEDS` 为该文件路径。每次刷新会重新读取。下例是同一公开源的两个不同分类。

```json
[
  {"url": "https://rss.arxiv.org/rss/cs.IR", "name": "arXiv · 信息检索"},
  {"url": "https://rss.arxiv.org/atom/cs.CL", "name": "arXiv · 计算语言学"}
]
```

## 浏览器验收

在 `frontend` 目录运行 `npm.cmd ci` 和 `npm.cmd run build`。在仓库根目录运行下方命令，需要当前 Python 环境安装 Playwright，Windows 上安装 Microsoft Edge。脚本启动真实 FastAPI 和 Vite 生产预览，用一次性 SQLite 文献库，通过浏览器导入 arXiv 原始 PDF、点击刷新、核对相关度和关键词并点击「查看原文」。随后只阻断后端的外网代理并重启服务，确认前端仍可读取同一时间和结果的 SQLite 缓存。

```powershell
$env:PYTHONPATH = 'backend/src'
.\.venv\Scripts\python.exe -X utf8 backend/tests/stage3_live_browser.py
```

2026 年 12 月 9 日在 Windows Edge 和当前代理环境实测，空库展示 20 篇 arXiv 论文。通过浏览器导入 arXiv 原始 PDF 后，手动刷新返回 8 篇去重后的推荐。第一条相关度为 11.39%，命中 `rag`、`retrieval-augmented`、`retrieval` 等词，点击按钮打开了 arXiv 原文页。[导入文献](https://arxiv.org/abs/2005.11401) · [榜首推荐](https://arxiv.org/abs/2612.11788)

将后端外网代理指向不可访问的地址后，刷新返回 HTTP 503，页面提示继续显示缓存。后端重启和浏览器重载均保留原结果和缓存时间。将测试库元数据修改为没有可比对的词后，浏览器显示无匹配提示。模拟 RSS 无公告时，实际访问官方 Atom 接口并返回 20 篇论文。

同一套浏览器验收也在本机打包的 `dist/Local-Paper-Search-RSS.exe` 上通过，验收使用独立 SQLite 文献库。

## 本机 HTTP 回归

固定 XML 样本用于验证元数据解析、去重、重新评分、错误码和重启后缓存。样本服务地址由脚本临时配置。真实订阅验收运行上面的浏览器脚本。

```powershell
$env:PYTHONPATH = 'backend/src'
.\.venv\Scripts\python.exe -X utf8 backend/tests/stage3_smoke.py
```

## 正式基准接口实测与前端交接

`POST /api/v1/benchmarks/search` 返回 HTTP 200，`document_count` 为 **10,000**，本次 `index_build_ms` 为 **10249.2203**。接口调用前后已核对临时个人文献库的记录和数据集的 SHA-256。

| `query` | `matches` | `same_ids` | `scan_ms` | `index_ms` | `speedup` |
| --- | ---: | --- | ---: | ---: | ---: |
| 队列 | 1665 | `true` | 2.1141 | 0.5690 | 3.72 |
| 倒排索引 查询延迟 | 1668 | `true` | 1.4547 | 0.9736 | 1.49 |
| 关键词共现（作者=江言之，2024–2025） | 148 | `true` | 1.4266 | 0.7134 | 2.00 |
| no_unique_term_917284 | 0 | `true` | 1.2347 | 0.0045 | 274.38 |
