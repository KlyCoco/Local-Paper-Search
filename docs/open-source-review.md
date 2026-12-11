# 开源许可与素材说明

本文件汇总项目对外发布时的许可范围、第三方依赖与素材来源说明，以及公开前仍需核清的待决事项。

## 许可与分发范围

| 对象 | 说明 |
| --- | --- |
| 原创代码与文档 | 采用 [MIT 许可证](../LICENSE)（`Copyright (c) 2026 Local-Paper-Search contributors`）。项目 MIT 声明不覆盖第三方库、字体、地图数据、纹理或用户自行导入的文献。 |
| 发行方式与 PyMuPDF | 本仓库仅发布源码与依赖清单，由用户在本机虚拟环境中安装依赖，不随仓库分发捆绑 PyMuPDF 的 EXE 或镜像。PyMuPDF 上游由 Artifex 提供 GNU AGPL 与商业许可选项；若后续改变分发形态或提供网络服务，请核对上游条款。[Artifex Licensing](https://artifex.com/licensing) |
| 前后端第三方依赖 | 前端（Vue 3、Vite、ECharts、Three.js、3d-force-graph、KaTeX 等）与后端依赖分别按 `frontend/package-lock.json` 和 `backend/requirements.txt` 安装，适用各自上游许可。若对外分发构建产物，应收集并保留对应版本的 LICENSE、NOTICE 与字体/模型声明（如 KaTeX 字体上游 MIT 声明）。 |
| 合成测试数据 | `backend/tests/fixtures/papers_30.json`、`papers_300.json` 与 `data/generated/papers_10000.json` 均由 `backend/scripts/generate_mock_data.py` 按默认种子生成，用于功能与万条检索性能复测。仓库不包含个人论文原件、运行期 SQLite 数据库、开发日志或密钥配置。 |

## 素材来源记录

- **三维知识宇宙纹理（8 张）**：位于 `frontend/src/components/KnowledgeUniverse/textures/`（6 张 PNG 与 2 张 WebP）。经项目成员确认，全部 8 张纹理均为 AI 生成；其中已有记录明确标注两张 PNG 使用 ImageGen，其余六张未记录具体平台，不作推断。详细清单见 [知识宇宙说明](knowledge-universe.md)。所有纹理文件均已确认不含 EXIF、GPS 或 XMP 元数据。
- **自定义图标与参考实现**：`frontend/public/brand-mark.svg` 与 `frontend/src/components/library/LwIcon.vue` 为项目内图形；知识宇宙视觉造型参考项目已在 [知识宇宙说明](knowledge-universe.md) 中列明。

## 公开前待决事项

- **词云地图坐标授权**：`frontend/src/components/chinaMapSilhouette.js` 使用 `geojson.cn` / DataV GeoAtlas 的 `100000` 行政区划矢量坐标并绘制南海诸岛附图，当前注释未包含明确的数据版本号与再分发许可条款。现阶段保留该功能，建议在切换为公开仓库前核清原始数据源及衍生图形的公开分发许可，或按核查结果补充署名与许可说明。[GeoJSON 数据页](https://geojson.cn/data/atlas/china) · [DataV GeoAtlas 说明](https://help.aliyun.com/zh/datav/datav-7-0/user-guide/datav-geoatlas-widgets/)
