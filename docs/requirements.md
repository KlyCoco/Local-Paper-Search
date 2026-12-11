# 首版范围与分工

本地单用户运行，前端为 Vue 3 和 JavaScript，后端为 Python 和 FastAPI，文献库为 SQLite。本页记录设计与验收目标；请求、字段和错误处理见 [API 约定](api.md)。

| 模块 | 首版交付 | 负责人 |
| --- | --- | --- |
| 文献库与版本 | 绑定本机资料目录，多格式导入、编辑元数据、查看原件与历史版本、双向删除及恢复 | 文献库与推荐负责人 |
| 检索与导出 | 倒排索引、TF-IDF、关键词/作者/年份组合检索、口语查询扩展；高亮命中词，显示原句和位置，导出含摘要的 CSV | 检索与性能负责人 |
| 关联与分析 | 根据共同关键词构建邻居关系；统计研究热点、作者发文量、年度趋势并导出统计报告 | 检索负责人提供关联图，推荐负责人整合统计页 |
| 领域动态 | 公共 RSS/Atom 文献、标题摘要与关键词的 TF-IDF 推荐、空库最新订阅、推荐理由、原文链接和离线缓存 | 文献库与推荐负责人 |
| 性能对比 | 至少一万条独立模拟记录，比较顺序扫描与倒排检索，在统计页展示结果表 | 检索负责人完成实验，推荐负责人接入统计页 |

## 文件、版本与删除

1. 同一受管路径首次导入为 V1，内容改变后再次导入或同步为 V2，内容相同则跳过。不同目录的同名文件分别管理。列表、搜索、关联、推荐和统计默认使用最新版；文献详情可打开以往各版的原件。
2. 在平台删除文件型文献时显示源路径，用户确认后将电脑原件移入 Windows 回收站。文献和全部版本进入平台回收站。若用户先在资源管理器删除源文件，应用在启动或刷新时同步回收。资料目录不可访问时保留记录。
3. 在平台恢复整篇文献可取回最新版及历史版本。恢复到原位置遇到其他文件时提示冲突。CSV 和结构化 TXT 一份文件可含多篇记录，删除某一条只回收这条库内记录，保留批量源文件。

4. 目录入库状态以当前有效版本及原件内容为准。手动导入结果逐文件保存，可查最近批次和历史。已入库文献可独立筛选，并打开各版原件预览。页面记住最近目录、筛选条件及滚动位置。

## 全文搜索和命中位置

| 资料 | 搜索和定位 |
| --- | --- |
| PDF | 按原页搜索，扫描页通过 OCR 提取文字；点命中结果打开对应页 |
| PPT、PPTX | 搜索幻灯片文字，显示并打开第几张；旧版 PPT 先转换 |
| DOC、DOCX | 转换为固定分页预览，索引和预览共用页码 |
| 普通 TXT、MD | 搜索正文，显示系统生成的“预览第几页” |
| CSV、模板 TXT | 搜索导入记录的标题、关键词、摘要等字段，以第几条记录定位 |

文献摘要由导入字段或手工填写提供，可为空。导出时保留已有摘要，空值留空。搜索结果另显示命中原句。转换或 OCR 失败的文件需给出原因，不能计作全文检索验收成功。

## 联调与验收

- 用一份真实课件生成 V1 和 V2。默认只搜到 V2 的新内容，统计只算一篇；历史版本里仍能打开 V1。
- 各选一份文件分别测试平台删除和电脑删除，验证同步后的列表、索引、关联、统计、回收站和恢复结果。另测暂时断开资料目录、删除 CSV 单条记录。
- 各格式用一条只在正文或记录内容中出现的词验收，并从结果打开对应页、幻灯片或记录。另用一句口语查询验证模糊检索，用共同关键词验证关联图。
- 启动完整服务，在浏览器验证空库最新订阅、真实文献导入和手动刷新，核对推荐理由、相关度和原文链接，断开后端外网访问后核对 SQLite 缓存和时间。
- 在真实前后端中导入文件、切换 RSS 并返回、刷新网页及重启前后端。核对文件状态、失败记录、版本快照和最新版本搜索命中。复现脚本为 `backend/tests/library_state_browser.py`，运行前先构建前端。
- 性能实验采用同一模拟库、同一组查询、相同筛选条件。逐篇扫描与倒排检索须返回相同编号集合。统计页表格列出查询、命中数、结果是否一致、两种耗时和加速比；索引构建耗时单列。


---

## 最终实际分工（2026-12-11）

本节为课程实训结束后的实际分工记录。上文保留项目启动时的设计与任务约定，不以后期分工覆盖原始计划。以下以最终抽样验收所使用的代码版本 `9fc97b7`、验收报告提交 `e3970c7` 及其可达提交历史为主要依据，结合开发过程中的协作记录整理。

为便于开源后的贡献识别，使用 GitHub 账号标识成员，不新增姓名、学号或联系方式。

| 成员 | 主要负责方向 |
| --- | --- |
| [KlyCoco](https://github.com/KlyCoco) | 文献检索、关联算法及交互、检索性能实验、阅读定位与跨模块修复 |
| [3114159027h-a11y](https://github.com/3114159027h-a11y) | 文献库管理、元数据与学术推荐、统计分析、三维知识宇宙、模拟数据生成及整体界面设计与重构 |
| 双方 | 需求与接口设计、模块集成、测试验证、功能调整及项目交付 |

### 按最终功能划分

| 功能模块 | 主要负责人及实际贡献 | 代表性代码或提交 |
| --- | --- | --- |
| 倒排索引与多级检索 | KlyCoco：构建哈希表与有序单链表倒排索引，实现多词项求交、多条件筛选、精确与模糊检索、加权 TF-IDF 排序、命中片段及全量 CSV 导出；后期增加中英文术语扩展、虚词过滤及索引快照复用。3114159027h-a11y：将检索接口接入正式文献库，并完善检索所使用的元数据与关键词来源。 | `services/index.py`、`search.py`、`terms.py`、`index_state.py`、`snippets.py`；[cff1361](https://github.com/KlyCoco/Local-Paper-Search/commit/cff1361)、[71ca848](https://github.com/KlyCoco/Local-Paper-Search/commit/71ca848)、[b8a9f68](https://github.com/KlyCoco/Local-Paper-Search/commit/b8a9f68)、[c5b8b32](https://github.com/KlyCoco/Local-Paper-Search/commit/c5b8b32) |
| 文献关联与阅读定位 | KlyCoco：实现基于共同关键词的带权文献关联算法、关联图组件与边权展示，完成检索结果高亮、命中页定位、阅读器交互优化，以及跨行文本、扫描文献检索和标签单复数匹配修复。3114159027h-a11y：参与文献详情与原文阅读功能的早期实现及整体界面集成。 | `services/related.py`、`snippets.py`、`RelatedPapers.vue`、`PaperReader.vue`；[7628198](https://github.com/KlyCoco/Local-Paper-Search/commit/7628198)、[44dafe0](https://github.com/KlyCoco/Local-Paper-Search/commit/44dafe0)、[2765ada](https://github.com/KlyCoco/Local-Paper-Search/commit/2765ada)、[6e8f28c](https://github.com/KlyCoco/Local-Paper-Search/commit/6e8f28c)、[e3d861c](https://github.com/KlyCoco/Local-Paper-Search/commit/e3d861c) |
| 文献管理与数据持久化 | 3114159027h-a11y：主要负责 SQLite 文献库、目录绑定与同步、多格式文献导入、元数据提取与补全、去重、版本管理、回收与恢复等基础业务。KlyCoco：参与后续跨模块修复，完善原件保护、跨目录识别、逐行重导、失败保护、批量操作、标签统一及阅读预览。 | `database.py`、`services/importer.py`、`extraction.py`、`lifecycle.py`、`pdf_metadata.py`、`metadata_backfill.py`；[a8da083](https://github.com/KlyCoco/Local-Paper-Search/commit/a8da083)、[54a191e](https://github.com/KlyCoco/Local-Paper-Search/commit/54a191e)、[48ea834](https://github.com/KlyCoco/Local-Paper-Search/commit/48ea834)、[634271d](https://github.com/KlyCoco/Local-Paper-Search/commit/634271d)、[105eaff](https://github.com/KlyCoco/Local-Paper-Search/commit/105eaff) |
| RSS 学术推荐 | 3114159027h-a11y：主要负责 RSS/Atom 订阅、内容获取与缓存、研究兴趣提取、基于 TF-IDF 与余弦相似度的推荐、推荐依据解释、订阅管理及后期 RSS 页面重构。双方共同参与 arXiv 下载入库等集成工作。 | `services/rss.py`、`recommendations.py`、`arxiv.py`、`RecommendationsView.vue`；[0b6e2bc](https://github.com/KlyCoco/Local-Paper-Search/commit/0b6e2bc)、[ab87d2c](https://github.com/KlyCoco/Local-Paper-Search/commit/ab87d2c)、[105eaff](https://github.com/KlyCoco/Local-Paper-Search/commit/105eaff) |
| 馆藏统计与三维知识宇宙 | 3114159027h-a11y：主要负责多维馆藏统计、关键词共现网络、研究趋势、馆藏质量与主题关联分析、Excel 可视化报告，以及三维知识宇宙的后端图数据、空间布局、场景渲染与交互。KlyCoco：负责地图热点词云的排布优化、岛屿及南海附图、检索性能图表优化，并参与统计关键词与标签一致性修复。 | `api/stats.py`、`services/stats_analysis.py`、`stats_report.py`、`api/knowledge_universe.py`、`KnowledgeUniverse/`、`KeywordCloud.vue`；[cca35e1](https://github.com/KlyCoco/Local-Paper-Search/commit/cca35e1)、[f3364a5](https://github.com/KlyCoco/Local-Paper-Search/commit/f3364a5)、[ceac9f7](https://github.com/KlyCoco/Local-Paper-Search/commit/ceac9f7)、[018e035](https://github.com/KlyCoco/Local-Paper-Search/commit/018e035)、[b8ce252](https://github.com/KlyCoco/Local-Paper-Search/commit/b8ce252) |
| 模拟数据与检索性能实验 | 3114159027h-a11y：编写可复现的模拟文献生成脚本，提供 30、300、10000 条数据集，参与 SQLite 联调、性能测量脚本补充及统计页接入。KlyCoco：主要负责顺序扫描与倒排索引的对比算法、性能接口、同库同查询的结果一致性验证、性能表及独立演示工作台，并完成最终抽样验收报告。 | `backend/scripts/generate_mock_data.py`、`services/benchmark.py`、`api/benchmarks.py`、`SearchBenchmarkTable.vue`、`SearchPlayground.vue`；[b14db5e](https://github.com/KlyCoco/Local-Paper-Search/commit/b14db5e)、[8e919c5](https://github.com/KlyCoco/Local-Paper-Search/commit/8e919c5)、[21ff97e](https://github.com/KlyCoco/Local-Paper-Search/commit/21ff97e)、[0d5a545](https://github.com/KlyCoco/Local-Paper-Search/commit/0d5a545)、[99534bb](https://github.com/KlyCoco/Local-Paper-Search/commit/99534bb)、[159587b](https://github.com/KlyCoco/Local-Paper-Search/commit/159587b)、[e3970c7](https://github.com/KlyCoco/Local-Paper-Search/commit/e3970c7) |
| 前端界面与交互 | 初期按模块并行实现：KlyCoco 负责检索页、高级筛选、分页、高亮、导出、关联图和性能展示；3114159027h-a11y 负责文献管理、详情、推荐与统计页，并完成前端整体接入。后期由 3114159027h-a11y 主要承担产品化界面重构、全局视觉与文字层级统一；KlyCoco 继续负责检索相关交互、阅读器、关联图、词云、性能图表及导航图标的局部调整。 | `frontend/src/views/`、`frontend/src/components/`、`frontend/src/styles/`；[bdf2747](https://github.com/KlyCoco/Local-Paper-Search/commit/bdf2747)、[05fa6fb](https://github.com/KlyCoco/Local-Paper-Search/commit/05fa6fb)、[d255144](https://github.com/KlyCoco/Local-Paper-Search/commit/d255144)、[c1db510](https://github.com/KlyCoco/Local-Paper-Search/commit/c1db510)、[9fc97b7](https://github.com/KlyCoco/Local-Paper-Search/commit/9fc97b7) |

### 共同开发与验收

双方共同完成需求讨论、接口约定、分支开发、模块联调、跨模块修复及成果融合。开发过程中使用 GitHub 进行版本管理，采用独立分支及 Git Worktree 等方式支持并行开发，并使用 AI 辅助编程工具开展方案设计、实现、审查及测试。共同署名的集成提交 [ab87d2c](https://github.com/KlyCoco/Local-Paper-Search/commit/ab87d2c) 涉及文献管理、元数据、RSS 等多个模块，不将其全部改动归于提交者个人。

最终抽样验收覆盖文献导入换版、命中页预览、组合筛选、分页、CSV 导出、删除后的检索更新，以及万条文献性能对比。四组查询的命中文献编号集合完全一致，三组有命中的查询加速约 2.00–5.07 倍；既有脚本异常及未覆盖范围见[最终抽样验收报告](acceptance-2026-12-11.md)。

本节描述的是成员实际承担的模块职责及代表性贡献，并非逐行代码作者认定。提交人、AI 辅助生成、合并操作者与具体设计贡献不能简单等同；未单独提交或经共同集成的工作不宜仅按提交次数、代码行数或最终文件修改者划分。
