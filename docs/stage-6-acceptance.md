# 第六阶段回归与交付验收

2026-12-09 在 Windows 上验收。后端基线为 `9b76bc0`，同一工作区中的文献管理、回收站和 RSS 网页入口一并参与验收。Python 3.13.6、Node.js 22.13.1、npm 10.9.2、Microsoft Edge 和临时 SQLite 库用于本轮测试。回收操作仅处理脚本在临时目录中创建的测试原件。Windows 回收站内的浏览器验收 PDF 可通过 `data/stage6-browser-*` 源路径辨认。

## 后端回归

| 命令 | 结果 | 已核对场景 |
| --- | --- | --- |
| `python -X utf8 -u backend/tests/stage1_smoke.py` | 通过，重启后读取 10 条 | TXT、Markdown、文本 PDF、扫描 PDF、CSV、模板 TXT、逐项失败、V1/V2 和历史预览。首轮未配置 LibreOffice，验证 DOCX、PPTX 返回逐项依赖错误。 |
| 配置 `PAPER_SEARCH_SOFFICE` 后重跑 `stage1_smoke.py` | 通过，重启后读取 14 条 | DOC、DOCX、PPT、PPTX 均成功。Word 第 2 页和幻灯片位置与预览一致，PPTX 隐藏页保留序号。 |
| `python -X utf8 -u backend/tests/stage1_search_smoke.py` | 通过 | PDF 第 2 页命中和预览像素一致，V2 生效后旧词退出，组合筛选、分页和全量搜索 CSV 正确。 |
| `python -X utf8 -u backend/tests/stage2_smoke.py` | 通过 | PATCH、V1/V2、Windows 回收、恢复冲突、文件锁定、外部移走原件、目录不可访问、CSV 单行回收，以及旧库迁移和重启。检索、关联与统计随有效状态变化。 |
| `python -X utf8 -u backend/tests/stage3_smoke.py` | 通过 | RSS 去重、缺失日期、回收后过滤、网络错误保留缓存和重启持久化。正式性能接口返回 10,000 条，四组命中数为 1665、1668、148、0，`same_ids` 均为 `true`。独立样本文件哈希和个人库记录通过隔离检查。 |
| `python -X utf8 -m unittest discover -s backend/tests -p 'test_search_*.py'` | 23 项通过 | 现行索引、检索、导出、关联与性能实验测试。 |

后端命令从仓库根目录运行，`python` 指向同一个虚拟环境。测试额外使用 `python-docx`、`python-pptx`、`Pillow`，扫描分支使用 `backend/requirements-ocr.txt`。本机的 Starlette TestClient 使用已安装的 `httpx2`。

```powershell
$env:PYTHONPATH = 'backend/src'
$libraryPython = '.\.venv\Scripts\python.exe'
& $libraryPython -X utf8 -u backend/tests/stage1_smoke.py
& $libraryPython -X utf8 -u backend/tests/stage1_search_smoke.py
& $libraryPython -X utf8 -u backend/tests/stage2_smoke.py
& $libraryPython -X utf8 -u backend/tests/stage3_smoke.py
& $libraryPython -X utf8 -m unittest discover -s backend/tests -p 'test_search_*.py'
```

补测 Office 时将 `PAPER_SEARCH_SOFFICE` 设为本机 LibreOffice `soffice.com` 的完整路径，再执行 `stage1_smoke.py`。本次补测复用了工作区已有的临时 LibreOffice。

## 前端与浏览器

在 `frontend` 目录执行 `npm.cmd ci`、`npm.cmd test` 和 `npm.cmd run build`。锁文件安装通过，最终 9 个测试文件共 40 项通过，生产构建生成 `frontend/dist`，构建资产指纹与浏览器验收使用的构建一致。首次构建恰逢入口开发，因 `LibraryView.vue` 尚未落盘而失败，入口齐备后重新构建通过。

浏览器脚本使用同一个临时资料目录中的两页 PDF、关联 CSV 记录和固定 RSS 源。脚本先通过 CLI 在临时库中登记目录，在 Edge 中用已登记的目录结果替代原生选择弹窗的返回。目录枚举、导入、保存、下载、回收、恢复及后续查询均由真实 FastAPI 处理。

| 流程 | 核对结果 |
| --- | --- |
| 导入及编辑 | 页面完成目录绑定流程，导入两页 PDF 和一条 CSV 记录，保存作者、年份、关键词及摘要。 |
| V1/V2、预览及导出 | 从两版的搜索结果打开对应版本第 2 页，浏览器收到的 PNG 与原件页渲染一致。V2 导入后旧词零命中，V1 下载文件逐字节一致，搜索 CSV 包含保存的摘要。 |
| 回收、恢复、关联与统计 | 删除确认框显示原件路径，真实 Windows 回收移走测试 PDF。回收后搜索零命中、关联节点退出、共享关键词数由 2 降到 1。恢复后 V2 原件字节、两个历史版本、命中、关联及统计恢复。 |
| RSS | 推荐页显示命中关键词和相关文献。订阅源断线时显示失败原因，保留推荐及更新时间，重载页面可读同一缓存。 |
| 统计 CSV 与基准 | 浏览器下载 `stats.csv`，核对关键词、作者和年份三类数据。正式接口返回 10,000 条，四组查询在页面上均显示“一致”，本次索引构建为 8047.9344 ms。 |

初次开发预览中，验收脚本把规模标签写成 `10,000`，页面实际显示 `10,000 条`。校正断言后，Edge 连接 Vite 生产预览和正式 FastAPI，整套流程通过，脚本退出码为 0。用以下命令复现，要求本机已安装 Microsoft Edge。

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd test
npm.cmd run build
Set-Location ..
$env:PYTHONPATH = 'backend/src'
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe -X utf8 -u backend/tests/stage6_browser.py
```

### 前端补充实测

前端用另一套临时资料复测了原生选择窗口取消（返回 204）、更换目录取消后保留列表、同一批次一项导入成功和一项损坏 PDF 失败、网页同步切换 V2，以及删除确认框的取消路径。恢复时用临时文件占据原路径，网页收到 409 并显示冲突原因，移走占用文件后恢复成功，搜索和统计重新计入。RSS 推荐的关联文献可打开详情，断线后仍显示上次成功的文章和时间戳。[前端实测记录](../frontend/README.md#文献管理与-rss-操作验收)

前端提交 `332d482` 补充了 Windows 原生窗口的人工复验。首次绑定 A 和切换到 B 时，目录选择与文件列表接口均返回 HTTP 200。网页依次显示 `A-native-selection.txt` 和 `B-native-selection.txt`，切换后 B 的列表里只有 B 的样本。从网页导入 B 的样本返回 HTTP 200，逐项结果为“已导入”。临时 SQLite 库核对到该文献的绑定目录编号为 2，版本为 V1。[原生窗口人工复验](../frontend/README.md#windows-原生目录窗口人工复验)

## 待验事项

- 含复杂字体、版式、嵌入对象的 Office 原件保真度。本轮四种 Office 格式使用可复现的简洁样本。
- 低清晰度、倾斜或手写扫描件的 OCR 准确率。本轮清晰图像可定位，测试词组中仍有 `ARCHIVE` 漏识为 `ARCHVE` 的情况。

## 交付范围

- 交付分支 `codex/rss-recommendations`。前端实测与实现已包含在远端提交 `b892b9a6ea5f15a299693f12136eb59b9cbc37c0`。
- 最终验收：`README.md`、`backend/tests/stage6_browser.py`、`docs/stage-6-acceptance.md`。
- 前端实现与材料：`frontend/README.md`、`frontend/src/App.vue`、`frontend/src/api/library.js`、`frontend/src/router.js`、`frontend/src/styles/app.css`、`frontend/src/utils/library-date.js`、`frontend/src/views/LibraryView.vue`、`frontend/src/views/PaperDetail.vue`、`frontend/src/views/RecommendationsView.vue`、`frontend/src/views/SearchPage.vue`、`frontend/src/views/TrashView.vue`、`frontend/src/__tests__/LibraryOperations.spec.js`。
