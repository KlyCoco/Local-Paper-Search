# 第一阶段导入验收

验收脚本生成可实际打开的原件，启动 Uvicorn 后通过 `/api/v1` 导入临时 SQLite 库。脚本移走绑定的原件目录，再启动一个 Uvicorn 进程，从同一数据库读取列表、详情、原件快照和预览。运行数据在验收结束后清理。

## 复现

在仓库根目录运行以下 PowerShell 命令。要验证四种 Office 格式，先让 `soffice` 可从 `PATH` 发现，或将 `PAPER_SEARCH_SOFFICE` 设为其绝对路径。脚本根据转换器和 OCR 依赖是否可用，验证转换成功或逐项失败。

```powershell
$libraryPython = '.\.venv\Scripts\python.exe'
& $libraryPython -m pip install -r backend/requirements-ocr.txt python-docx python-pptx Pillow
$env:PYTHONPATH = 'backend/src'
$env:PYTHONUTF8 = '1'
& $libraryPython backend/tests/stage1_smoke.py
```

旧版 DOC 和 PPT 样本由 LibreOffice 生成，脚本检查 OLE 文件头。扫描样本在 PDF 第 2 页只嵌入栅格图像，第 1 页保留文字层。性能数据位于 `data/generated/papers_10000.json`，验收脚本使用独立的临时文献库。

## 实测结果

2026-12-09 在 Windows 上使用 Python 3.13.6、Uvicorn 0.56.0、LibreOffice 26.8.3.1 和 RapidOCR 1.2.3 验收。首次批量导入 **13 条成功、5 项失败**，成功项均为 V1。再次导入产生 **1 个新版本、3 项跳过、2 项失败**。Multipart 上传产生 **1 条新记录、2 项跳过、3 项失败**。移走资料目录并重启服务后，列表仍有 **14 条**，详情、原件快照、历史预览和正文片段仍可读取。

| 场景 | 实测 |
| --- | --- |
| 普通 TXT、Markdown | 第 2 个固定预览页与 `preview_page/2` 对应。已查看中文 TXT 预览。 |
| 文本 PDF | 原件第 2 页为空白页，第 3 页正文仍返回 `pdf_page/3`，预览打开原件第 3 页。 |
| 扫描 PDF | 文字层与图像页混排的样本可导入，`SCANNED` 定位到 `pdf_page/2`，无可识别文字的图像页逐项失败。实测 `ARCHIVE` 漏识一个字母。 |
| PPT、PPTX | 两种格式的正文和预览均按幻灯片编号。PPTX 隐藏的第 2 张仍可预览，第 3 张序号正确。 |
| DOC、DOCX | 两种格式均生成固定预览，第 2 页正文返回 `preview_page/2`。 |
| CSV、模板 TXT | 第 2 条缺标题并逐项失败，第 3 条仍是 `record/3`，`page` 为 `null`。CSV 带引号字段内的换行不影响记录号。重复上传相同批次会跳过成功项。 |
| V1、V2 和失败隔离 | TXT 改动后沿用 `paper_id` 进入 V2，目录内同名文件各自建档。损坏 PDF 的更新失败，V1 正文和快照仍能读取。目录外文件请求逐项失败。 |
| 缺少转换或 OCR 依赖 | 另启临时服务模拟 OCR 不可导入，并省去 LibreOffice 配置。四种 Office 格式和扫描 PDF 分别返回原因，同批普通 TXT 成功入库。 |

## 待验证

- 在桌面手动打开原生文件夹选择器，验证选定和取消。服务验收使用同库的命令行绑定入口。
- 用复杂排版的 Office 文档扩展渲染覆盖，用低清晰度和手写扫描件评估 OCR 准确率。
