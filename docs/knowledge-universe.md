# 文献知识宇宙

## 独立演示

分支为 **codex/knowledge-universe**，共同基线为 **3afe0b6**。在知识宇宙 worktree 根目录运行下列命令。启动器从该 worktree 加载前端和后端，分别监听 **5176** 和 **8006**，并检查前端、后端与 Vite 代理。

首次安装前端依赖时，在 worktree 根目录执行：

~~~powershell
npm --prefix frontend ci
~~~

启动器优先使用 worktree 自带的 Python 虚拟环境。也可通过环境变量指定已经安装项目后端依赖的 Python 解释器。例如，从仓库根目录使用项目解释器和已有馆藏初始化演示快照：

~~~powershell
$env:UNIVERSE_PYTHON = '.\.venv\Scripts\python.exe'
.\scripts\start_knowledge_universe.bat --snapshot-from '.\data\library\library.sqlite3'
~~~

后续启动执行同一启动脚本即可。启动脚本默认使用 worktree 下的 **data/knowledge-universe/library.sqlite3**，支持用 **--database 文件名.sqlite3** 选择同目录下的另一个演示数据库。快照通过 SQLite 的只读连接复制，可用于验证已有文献数据；直接启动空数据库时可通过演示环境的文献管理页导入资料。日志位于同一目录。使用 Ctrl+C 停止服务。

打开 [本地知识宇宙](http://127.0.0.1:5176/knowledge-universe.html) 即可探索。标准分析链接打开现有统计页，浏览器返回键可回到独立演示。

## 数据接口

演示后端通过 **paper_search.knowledge_universe_dev:create_knowledge_universe_app** 加载现有应用，并挂载知识宇宙路由。三个端点共享前缀 **/api/v1/knowledge-universe**。

| 请求 | 参数 | 返回 |
| --- | --- | --- |
| GET 前缀 | limit 默认 120，范围 10–200。focus 可传关键词 ID | revision、paper_count、keyword_count、core_frequency、nodes、links、link_count。节点包含 id、label、count。边包含 source、target、count、strength |
| GET 前缀/keywords | q 长度 1–200 | items 数组，最多 12 个匹配节点，可从全库定位展示预算之外的关键词 |
| GET 前缀/keyword | keyword 传关键词 ID。page 默认 1。page_size 默认 12，范围 1–50 | node、neighbors、neighbor_count、papers、page、page_size。neighbors 最多 40 项，含 cooccurrences 与 strength。papers 含字符串 paper_id、title、year |

数据来自 SQLite 活跃文献的标题、年份与已保存关键词，关键词的大小写、全角和既有别名沿用共同基线 **/api/v1/stats** 所用的 **keyword_labels**。每篇文献对单个关键词和单组关键词对最多贡献一次计数。搜索按归一化的关键词 ID 匹配。节点 ID 对应可直接传到关键词详情接口的归一化值，文献 ID 对应现有详情路由。

**count** 表示覆盖或共现的文献数。**strength** 表示 Jaccard 系数，即共现文献数除以至少包含两词之一的文献数，用于布局吸引力。界面的“最少共现”按文献数筛选弧线。边按实际计数和强度优先展示，上限 600 条，**link_count** 统计截断前当前节点集合内的边。聚焦时，目标节点及其强关联节点优先纳入展示预算。

挂载中的页面在可见时每约 22 秒检查一次馆藏版本，窗口重新聚焦也会检查。刷新时沿用已有关键词的三维坐标，新节点与星体尺寸采用过渡。默认标签按频次、距离和屏幕空间选取，悬停与选中的关键词优先可见。多条重复共现关系支持布局形成局部星团，无充分重复共现时由实际连线与力场组织空间。

## 依赖和许可证

| 本地依赖 | 锁定版本 | 许可证 |
| --- | --- | --- |
| [3d-force-graph](https://github.com/vasturiano/3d-force-graph) | 1.80.3 | MIT |
| [Three.js](https://github.com/mrdoob/three.js) | 0.187.0 | MIT |
| [d3-force-3d](https://github.com/vasturiano/d3-force-3d) | 3.0.6 | MIT |
| [three-forcegraph](https://github.com/vasturiano/three-forcegraph)，传递依赖 | 1.43.7 | MIT |
| [three-render-objects](https://github.com/vasturiano/three-render-objects)，传递依赖 | 1.46.0 | MIT |

交互和弧线由 3d-force-graph 提供，三维底座使用同一份 Three.js。标签使用相机投影后的 DOM，星尘使用 **Points** 和 **BufferGeometry**，柔光使用本地生成纹理。生产构建的三维资源随应用提供。造型参考了两份项目的空间层次与粒子表现思路。[galaxy-explorer](https://github.com/zjoooooo/galaxy-explorer)，[galaxy-3d](https://github.com/absurdfounder/galaxy-3d)

## 紫色视觉版

默认桌面镜头按相机视场角将空间边界校准为画布高度的约 74.6%。窄屏按画布宽度适配。球体由核心、内环和外围的连续半径带组织，星体先沿球面方向均匀排布，再由径向力、碰撞和共现吸引细调。相同覆盖数使用相同尺寸。半透明边界、独立轨道、星云和分布在不同深度的背景粒子共同构成空间。弱共现弧线采用批量几何低亮显示，有重复共现的关系和当前节点的直接关系使用更醒目的笔触。选中时只在少量最强弧线上显示流动粒子。

据项目成员确认，以下八张纹理均由 AI 生成并提供给项目。已有记录明确标注其中两张使用 ImageGen。

| 应用内贴图 | 来源及用途 |
| --- | --- |
| **galaxy.webp**、**nebula.webp** | 当前场景直接加载的星系和星云纹理 |
| **star-surface.png** | 用户「宇宙素材」中的「湍流等离子星云纹理-1」，用于核心球体自发光纹理 |
| **soft-glow.png** | 「柔和白色圆形光晕-2」，保留透明度并在采样时柔化四边 |
| **sparkle.png** | 「白蓝星芒闪耀-3」，用于深空亮星及核心微粒 |
| **nebula-mist.png** | 「透明背景的缭绕星云烟雾-4」，分布于多个世界空间深度 |
| **photosphere-grain.png**、**deep-space.png** | 内置 ImageGen 补充的光球颗粒纹理与远处天空底图 |

本地贴图位于 **frontend/src/components/KnowledgeUniverse/textures/**。紫色色阶及渲染参数由 **universeConfig.js**、**universeVisuals.js** 与模块 CSS 控制。硬件 WebGL 使用低分辨率高阈值 Bloom。检测到软件 WebGL 时采用局部星体光晕并限制画布内部像素数，以降低每帧渲染开销。

补充素材的生成提示词如下。

- **photosphere-grain.png** Create one production-ready, flat seamless-looking grayscale equirectangular UV diffuse texture for a 3D stellar photosphere. A close-up neutral white/gray solar granulation material map edge to edge, equal overall brightness across its entire rectangle, with a layered network of subtly mottled fine dark intergranular lanes, luminous small pale granules and a few irregular soft filament ridges. Realistic scientific solar photography character, balanced medium spatial contrast so it stays visible on a tiny sphere, and organic variation at two scales. Fill the rectangular image with the material; wide two-to-one if possible. No spherical object, no disk contour, no perspective, no text, no stars, no background, no lens flare, no shadow or directional illumination baked in, no orange color. The WebGL material and dynamic lighting supply all shading and tint.
- **deep-space.png** Flat equirectangular deep-space background texture for the inside of a WebGL sky sphere, 2:1 panoramic. Near-black charcoal with a very faint cool-neutral olive cast and a few isolated tiny photographic stars, mostly understated soft gray, with 2 or 3 slight warm ivory pinpoints. Very sparse, distributed evenly without conspicuous constellations; dim and quiet so bright foreground 3D objects stand out. Make edges equally dark and longitude-wrap-friendly. No horizon, galaxies, prominent cloud bands, lens flare, large dots, planet, rings, text, grid, border or bright central feature. Subtle professional astronomical observatory aesthetic.

## 文件与集成

| 文件 | 职责 |
| --- | --- |
| **backend/src/paper_search/api/knowledge_universe.py** | 只读图谱、搜索与关键词详情 |
| **backend/src/paper_search/knowledge_universe_dev.py** | 演示后端入口 |
| **backend/tests/test_knowledge_universe.py** | 核对统计口径、共现计数、详情分页、聚焦与版本刷新 |
| **frontend/src/components/KnowledgeUniverse/** | 页面、工具、搜索、详情、场景、数据转换、布局和视觉参数 |
| **frontend/knowledge-universe.html**、**frontend/src/knowledge-universe-demo.js**、**frontend/vite.universe.config.js** | 演示前端入口及构建配置 |
| **frontend/package.json**、**frontend/package-lock.json** | 依赖与构建命令 |
| **frontend/src/__tests__/UniverseLayout.spec.js** | 并列核心、空间分层、星团依据与布局延续 |
| **scripts/start_knowledge_universe.bat**、**scripts/start_knowledge_universe.py** | Windows 演示启动器、隔离馆藏快照与独立端口 |

主分支集成时，在正式 API 装配中注册 **create_knowledge_universe_router(database)**，并将正式知识宇宙路由指向 **KnowledgeUniverse.vue**。模式切换由主智能体在统计页统一接入。若统计页合并了新的关键词清洗逻辑，集成时需协调同一份关键词归一化及来源规则，并重新核对频次与共现口径。

## 验证命令

在 worktree 根目录执行：

~~~powershell
npm --prefix frontend test
npm --prefix frontend run build
npm --prefix frontend run build:universe
$env:PYTHONPATH = 'backend/src'
& $env:UNIVERSE_PYTHON -m unittest discover -s backend/tests -p 'test_*.py'
~~~

知识宇宙构建产物位于 **frontend/dist/knowledge-universe**，启动演示后可通过页面确认 WebGL、馆藏统计、镜头预设、旋转和缩放、搜索、共现筛选、全屏、关键词详情及文献详情路由。前端基础构建和知识宇宙构建均从同一锁文件安装依赖。
