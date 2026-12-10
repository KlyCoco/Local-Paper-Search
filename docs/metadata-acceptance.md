# PDF 元数据验收记录

2026 年 12 月 10 日使用四篇真实 arXiv 版本 PDF。先离线提取，再与各自官方摘要页中的引用标题和完整作者序列核对。标题比较允许大小写、空白及排版符号差异。引用字段中的姓、名格式统一为署名顺序后，作者逐人按顺序精确比较。

| 论文和版本 | 旧版作者数 | 本次作者数 | 年份及证据 | 生成关键词示例 |
| --- | ---: | ---: | --- | --- |
| [GPT-3 v4](https://arxiv.org/abs/2005.14165v4) | 4 | 31/31 | 2020，原件 arXiv 版本日期 | Language Models、Few-Shot Learners、GPT-3 |
| [Llama 2 v2](https://arxiv.org/abs/2307.09288v2) | 3 | 68/68 | 2023，原件 arXiv 版本日期 | Llama 2、Fine-Tuned Chat Models、large language models |
| [BERT v2](https://arxiv.org/abs/1810.04805v2) | 4 | 4/4 | 2019，原件 arXiv 版本日期，亦与会议论文年份相符 | BERT、Deep Bidirectional Transformers、Language Understanding |
| [ViT v2](https://arxiv.org/abs/2010.11929v2) | 12 | 12/12 | 2021，首页明确标注发表于 ICLR 2021 | IMAGE RECOGNITION、Vision Transformer、convolutional networks |

四篇的原件标题均与引用标题匹配，且原文没有检测到关键词栏或嵌入关键词。表中关键词由本地算法从标题和摘要提取，页面标记为算法生成。BERT 的 arXiv 首次提交在 2018 年，表中的 2019 来自所测 PDF 的 v2 日期，另可核对会议论文的正式年份。[BERT 会议论文记录](https://aclanthology.org/N19-1423/)

## 已有文献补全

Edge 使用临时 SQLite 文献库，预先存入四篇原件快照以及旧式文件名标题和截断作者。通过文献管理页面批量补全，四条均更新成功。BERT 的人工作者、主动留空的年份及关键词保持原值。随后用 ViT 验证可选的 arXiv 外部补全，官方标准大小写标题及来源标签正确显示。四篇原件字节、原有正文片段和 V1 版本号均保持一致。

批量补全以当前已存 PDF 快照为准。既有非空字段仍保留，只有确认为同一名单的截断作者、文件名占位标题、经核实的等价标题格式，或可被原文关键词替代的算法关键词允许更新。更早记录缺少来源的，界面会注明。人工字段始终受保护。

## 复现

在 `frontend` 构建前端后，从仓库根目录运行下列命令。测试使用 Edge 和 Playwright，需访问 arXiv 官网引用记录。真实样本缓存在 `data/metadata-validation`，测试库单独创建。

```powershell
$env:PYTHONPATH = 'backend/src'
.\.venv\Scripts\python.exe -X utf8 backend/tests/metadata_real_papers.py
```
