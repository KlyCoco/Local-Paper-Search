# Local-Paper-Search

Local-Paper-Search 是一个本地文献检索项目，目标是帮助用户从自己的文献库中查找资料。

## 当前状态

后端提供目录绑定与同步、逐项导入、SQLite 文献库、历史版本及分页预览、元数据编辑、回收与恢复、检索、统计及 RSS 推荐。启动后的交互式接口文档位于 `http://127.0.0.1:8000/docs`。

实测结果和复现命令见 [最终回归与交付验收](docs/stage-6-acceptance.md)、[第一阶段导入验收](docs/stage-1-import.md) 和 [第二阶段版本管理验收](docs/stage-2-versions.md)。

## Windows 双击启动

第二阶段本机交付包为 `dist/Local-Paper-Search-Stage2.exe`。双击后会在本机启动服务并打开默认浏览器，关闭启动窗口即可退出。源码模式使用根目录 `start_dev.bat`，浏览器入口为 `http://127.0.0.1:5173`。[第二阶段验收](docs/stage-two-acceptance.md)

从项目的 `dist/` 启动时会沿用已有的 `data/library/library.sqlite3`。如果把可执行文件单独放到其他位置，默认使用 `%LOCALAPPDATA%/Local-Paper-Search/library/library.sqlite3`。Office 转换需要本机 LibreOffice，扫描 PDF 的 OCR 需要打包环境已经安装 OCR 依赖。若数据目录已有 `rss-feeds.json`，启动器会将其用作订阅配置。

在已经配置好项目 `.venv` 的 Windows 环境中重新打包，可执行以下命令。复用已构建的 `frontend/dist` 时加 `-ReuseFrontendBuild`。

```powershell
& .\backend\scripts\build_windows.ps1
```

## 启动后端

在仓库根目录运行以下 PowerShell 命令。需要 Python 3.12 或更新版本。

```powershell
python -m venv .venv
$libraryPython = '.\.venv\Scripts\python.exe'
& $libraryPython -m pip install -r backend/requirements.txt
& $libraryPython -m uvicorn paper_search.main:app --app-dir backend/src --host 127.0.0.1 --port 8000
```

默认数据库为 `data/library/library.sqlite3`。要使用临时库，在启动服务和运行下方绑定命令的终端中都设置 `PAPER_SEARCH_DB` 为同一个 SQLite 文件的绝对路径。`data/generated/papers_10000.json` 供独立性能测试使用。

- DOCX 和 PPTX 由 `requirements.txt` 中的 Python 库直接解析。DOCX 使用固定分页的文本预览，PPTX 每张幻灯片对应一页文本预览。
- DOC 和旧版 PPT 需要 [LibreOffice](https://www.libreoffice.org/download/)，导入时由后端无界面运行。在安装 Python 依赖后，运行 `& .\backend\scripts\setup_office.ps1` 检测，或加 `-Install` 通过 WinGet 安装 The Document Foundation 发布的 LibreOffice。
- 若系统安装需要管理员权限，可从官网下载安装包，再运行 `& .\backend\scripts\setup_office.ps1 -Install -MsiPath '<path-to>\LibreOffice.msi'`。脚本验证发布者签名，将文件解包到当前用户的 `%LOCALAPPDATA%\Programs\LibreOffice`。
- 后端会检查 `PATH`、Windows 默认目录和应用注册路径。自定义安装可在启动后端的终端设置 `$env:PAPER_SEARCH_SOFFICE = '<LibreOffice-install-dir>\program\soffice.exe'`，也可使用同目录的 `soffice.com`。LibreOffice 安装在项目之外。
- 启用扫描 PDF 的中英文 OCR 时，执行 `& $libraryPython -m pip install -r backend/requirements-ocr.txt` 后重启服务。
- RSS 推荐默认使用 arXiv 学术订阅源。若要自定义订阅，将 `PAPER_SEARCH_RSS_FEEDS` 设为 UTF-8 订阅配置 JSON 的路径。[RSS 配置及第三阶段验收](docs/stage-3-rss.md)

## 启动前端

先启动上面的 FastAPI 服务。另开 PowerShell 终端，在仓库根目录运行。推荐使用 Node.js 22。

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

打开 [本地文献库](http://127.0.0.1:5173)。搜索入口为 `/search`，文献管理和回收站分别为 `/library` 和 `/trash`，统计和 RSS 推荐分别为 `/stats` 和 `/recommendations`。Vite 默认将 `/api/v1` 转发到 `http://127.0.0.1:8000`。使用其他后端端口时，在启动 Vite 前设置 `PAPER_SEARCH_BACKEND`。

在 `frontend` 目录运行以下命令验证测试、构建和本地生产预览。Vite 会将构建结果输出到 `frontend/dist`。

```powershell
npm.cmd test
npm.cmd run build
npm.cmd run preview
```

部署时将 `/api/v1` 转发给 FastAPI，将其余应用路径回退到 `index.html`，以支持直接访问文献详情及刷新页面。

## 最小导入示例

服务运行时，在另一个 PowerShell 终端从仓库根目录执行以下命令。桌面环境也可以调用 `POST /api/v1/folders/select` 打开文件夹选择器，用返回的 `folder_id` 代替命令行绑定结果。

```powershell
$libraryPython = '.\.venv\Scripts\python.exe'
$env:PYTHONPATH = 'backend/src'
$sampleDir = Join-Path (Get-Location) 'data/import-demo'
New-Item -ItemType Directory -Force -Path $sampleDir | Out-Null
Set-Content -LiteralPath (Join-Path $sampleDir 'sample.txt') -Value 'Local paper search example.' -Encoding utf8
$binding = & $libraryPython -m paper_search bind-folder $sampleDir | ConvertFrom-Json
$base = 'http://127.0.0.1:8000/api/v1'
$body = @{ folder_id = $binding.folder_id; relative_paths = @('sample.txt') } | ConvertTo-Json
$batch = Invoke-RestMethod "$base/papers/import" -Method Post -ContentType 'application/json' -Body $body
$batch.items
$paperId = $batch.items[0].paper_id
Invoke-RestMethod "$base/papers"
Invoke-RestMethod "$base/papers/$paperId" | ConvertTo-Json -Depth 6
```

在空库中首次导入返回 `imported` 和 `version: 1`。详情会显示 `text_segments`，示例正文定位为 `preview_page`，页码为 `1`。同一原件再次导入时，内容一致返回 `skipped`，内容变化并解析成功时追加下一版。

## 开发入口

| 位置 | 内容 |
| --- | --- |
| [docs/api.md](docs/api.md) | 前后端接口与联调样例 |
| [docs/requirements.md](docs/requirements.md) | 首版范围与双人分工 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 提交信息与协作约定 |
| [backend/](backend/) | Python 后端，源码包位于 `src/paper_search/` |
| [frontend/](frontend/) | Vue 前端，`src/` 下分为接口调用、页面、组件 |
| [data/](data/) | 本机运行数据与文献原件 |

## 获取仓库

这是一个私有仓库。请使用拥有仓库访问权限的 GitHub 账号认证，再运行以下命令：

```bash
git clone https://github.com/KlyCoco/Local-Paper-Search.git
cd Local-Paper-Search
```
