# Local-Paper-Search

Local-Paper-Search 是一个在自己电脑上运行的中英文文献库。把论文和课件导入后，可以按词、作者或年份检索，打开命中页，也可以沿着共同关键词发现相关文献。项目源于大学本科数据结构课程综合实训（实践周），由两位成员合作开发。

## 从一篇文献开始

1. 在「文献管理」中上传文件，或在「目录与工具」绑定本机目录、选择原件导入。支持 TXT、CSV、Markdown、PDF、DOCX、DOC、PPTX 和 PPT。可编辑标题、作者、年份、关键词和摘要；自动提取结果取决于文件内容与版式。
2. 打开「文献检索」。知道具体术语时用精准检索，只记得部分描述时用模糊检索。例如，用“图神经网络”可召回索引中命中已收录英文别名的文献。可叠加作者、关键词和年份范围，查看命中片段，并将全部匹配导出为 CSV。
3. 从结果进入详情。PDF 命中可定位到页，幻灯片按张定位，结构化记录按记录号定位。更新同一原件后可查看版本历史，默认检索使用当前有效版本。绑定目录中的原件会参与同步与回收操作，初次试用建议选几份文件副本。
4. 在「统计分析」查看热点词、作者发文量、年度分布和关键词共现，或导出 CSV、Excel 统计报告。切换「知识宇宙」即可在三维场景里搜索关键词、查看邻居并回到对应文献。文献详情图的节点代表论文，知识宇宙的节点代表关键词。
5. 在「RSS 推荐」配置订阅源、刷新学术动态。空库可浏览最新条目；有馆藏后可查看基于关键词和文本相关性的推荐理由。刷新订阅、下载外部论文和在线元数据补全需要网络；启用 Crossref 或 OpenAlex 查询时会向相应服务发送标题或 DOI。

## 安装与启动

以下命令适用于 Windows PowerShell。准备 Git、Python 3.12 或 3.13、Node.js 22 或 24（含 npm）。项目以源码形式提供。首次安装需要网络；下方 pip 命令会在本机虚拟环境中安装 PyMuPDF 等后端依赖。SQLite 随 Python 提供。

~~~powershell
git clone https://github.com/KlyCoco/Local-Paper-Search.git
cd Local-Paper-Search
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm.cmd --prefix frontend ci
.\start_dev.bat
~~~

启动器会打开浏览器。默认前端为 `http://127.0.0.1:5173`，后端接口文档为 `http://127.0.0.1:8000/docs`。关闭启动窗口可停止服务。以后可直接双击项目根目录的 `start_dev.bat`。若提示端口已占用，先检查是否已有项目实例在运行。

需要分开启动时，从仓库根目录打开两个 PowerShell 窗口，各运行一条命令：

~~~powershell
& .\.venv\Scripts\python.exe -m uvicorn paper_search.main:app --app-dir backend/src --host 127.0.0.1 --port 8000
~~~

~~~powershell
npm.cmd --prefix frontend run dev
~~~

| 配置 | 何时需要 |
| --- | --- |
| SQLite | 默认库位于 `data/library/library.sqlite3`。要使用独立库，在启动后端前设置环境变量 `PAPER_SEARCH_DB` 为目标数据库路径。 |
| LibreOffice | 旧版 DOC、PPT 转换需要本机安装 LibreOffice。可运行 `backend/scripts/setup_office.ps1` 检测；非标准安装路径可通过 `PAPER_SEARCH_SOFFICE` 指向可执行文件。 |
| 扫描 PDF | 需要识别图像中文字时，在项目虚拟环境安装 `backend/requirements-ocr.txt` 并重启后端。纯文本 PDF 的正文提取可直接使用基础依赖。 |
| 订阅与元数据 | 自定义订阅配置文件可通过 `PAPER_SEARCH_RSS_FEEDS` 指定。使用 OpenAlex 密钥时通过 `PAPER_SEARCH_OPENALEX_API_KEY` 环境变量提供。 |
| 自定义端口 | 更改后端端口时，在启动 Vite 前将 `PAPER_SEARCH_BACKEND` 指向实际后端地址。 |

## 检索是怎样工作的

- **倒排索引与多条件检索**。哈希表将词项映射到按文献 ID 排列的单链表。每条倒排记录保存字段词频和出现位置。精准模式从短倒排表开始求交；模糊模式合并候选，再用作者、关键词集合和年份条件筛选。
- **中英文模糊检索**。中文分词、英文规范化和本地同义词表共同处理缩写、中英术语与部分口语表述。原查询词权重为 1，扩展词为 0.5。跨语言覆盖取决于已收录的术语，检索可离线运行。[术语表](backend/resources/synonyms.json)
- **改进的 TF-IDF**。字段内使用对数词频 `1 + ln(tf)`，逆文档频率为 `1 + ln((N + 1)/(df + 1))`。标题、关键词、摘要、正文权重依次为 3、3、2、1。系统累加查询词贡献，按总分降序排列，同分按文献 ID 排序。[检索实现](backend/src/paper_search/services/search.py)
- **索引快照复用**。同一后端进程内，搜索、翻页、导出和关联查询可共享已建索引。SQLite 跟踪馆藏修订号；数据变化后按需重建，发布前再次核对修订号，避免把过期结果交给后续请求。[快照管理](backend/src/paper_search/services/index_state.py)
- **两类关联图**。文献之间用共同关键词数确定边权；知识宇宙按词计算覆盖篇数、两词共现数和 Jaccard 强度，可探索常一起出现的研究主题。

## 万条文献检索实验

在「统计分析 → 检索性能分析」运行实验即可复测。实验读取仓库自带的 10,000 条模拟记录，对同一查询分别用顺序扫描和倒排索引求候选 ID 集合，每种方法交替测量 7 次，取中位数。建索引单独计时。

一次 Windows 本机验收中，4 组查询的完整 ID 集合全部一致。三组有命中的查询返回 1,665、1,668 和 148 条，倒排检索分别加速约 **5.07、2.20 和 2.00 倍**，一次建索引约 **3.45 秒**。这些数字衡量已准备好数据上的候选检索，页面渲染、网络往返、文献解析和相关性排序耗时均在此口径之外。[完整数据与测试条件](docs/acceptance-2026-12-11.md)

## 项目结构与许可

后端使用 Python、FastAPI、SQLite、jieba 和 PyMuPDF；前端使用 Vue 3、Vite、ECharts、Three.js 和 3d-force-graph。接口、文献解析和索引代码位于 [backend](backend/)，页面、图表与交互位于 [frontend](frontend/)。开发时可参考[接口文档](docs/api.md)和[协作约定](CONTRIBUTING.md)。

项目贡献者有权授权的原创代码与文档采用 [MIT 许可证](LICENSE)。第三方库、字体、地图、纹理及导入的论文各自适用其授权；项目 MIT 许可不授予这些内容的额外权利。PyMuPDF 提供 AGPL 与商业许可选项，分发含该组件的应用前请核对适用条款。[PyMuPDF 授权说明](https://artifex.com/licensing)

地图词云仅用于课程实训的可视化演示，部分坐标参考 GeoJSON.cn / DataV GeoAtlas，相关素材的再分发授权及地图审核状态尚未确认，不纳入本项目 MIT 授权范围；详见[素材与许可说明](docs/open-source-review.md)。
