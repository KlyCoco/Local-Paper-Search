# 本地文献库前端

前端使用 Vue 3、Vue Router 和 Vite。推荐使用 Node.js 22。先在仓库根目录启动后端，再在另一个终端启动前端。

```powershell
# 仓库根目录，后端终端
.\.venv\Scripts\python.exe -m uvicorn paper_search.main:app --app-dir backend/src --host 127.0.0.1 --port 8000

# 前端终端
cd frontend
npm ci
npm run dev
```

| 路径 | 页面 |
| --- | --- |
| `/search`（`/` 自动跳转） | 检索、筛选、定位预览及全量结果导出 |
| `/papers/:paperId` | 文献元数据、历史版本、命中预览和关联图 |
| `/stats` | 关键词、作者、年度统计、CSV 下载和万条性能实验 |
| `/playground` | 独立组件演示，可选择仓库样本或真实 API |

开发服务默认访问 `http://127.0.0.1:5173`。开发和本地生产预览都将 `/api/v1` 转发到 `http://127.0.0.1:8000`。若后端端口不同，在启动 Vite 前设置 `PAPER_SEARCH_BACKEND`。

```powershell
# frontend 目录
npm test
npm run build
npm run preview
```

构建输出为 `frontend/dist`。部署时将 `/api/v1` 转发给 FastAPI，并将其余应用路径回退到 `index.html`，以支持直接访问详情页及刷新。同源部署可使用默认配置。

## 浏览器验收

使用 Microsoft Edge、Vite 和实际 FastAPI 服务验证。开发服务与生产构建预览均通过。

| 流程 | 实测 |
| --- | --- |
| 两页 PDF 检索与定位 | 精确检索第二页独有词 `PAGE2ONLY`，命中《两页检索课件》编号 1 的 V2 第 2 页。详情显示原摘要及 V1、V2。点击定位按搜索返回的 URL 请求 `/api/v1/papers/1/versions/2/preview?page=2`，成功显示 PNG。 |
| 关联图 | 编号 1 的邻居包含共享“信息检索”的编号 2，点击节点打开其详情。 |
| 统计和下载 | 页面显示关键词、作者和年度计数。点击下载得到 `stats.csv`，表头为 `metric,label,count`，包含三组统计。 |
| 万条性能表 | 真实 POST 返回 10,000 条实验记录，四组完整命中编号集合一致。生产预览这次的索引构建耗时单独显示为 8,403.1 ms。 |
| 组件演示和窄屏 | 演示入口可使用样本运行性能表。375 px 宽度直接打开文献详情时，页面无横向溢出。 |

前端 38 项组件及 API 测试通过，`npm run build` 成功。
