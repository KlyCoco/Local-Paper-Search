# 第二阶段文献版本管理验收

## 复现

在 Windows 上打开 PowerShell，从仓库根目录运行。脚本在 `data/` 下创建专用临时目录和 SQLite 库，启动本机 Uvicorn，通过 HTTP 验收后重启服务核对数据。Windows 回收测试只处理脚本新建的、以 `paper-search-test-` 开头的 TXT。被回收的测试 TXT 可在 Windows 回收站中识别。

```powershell
$libraryPython = '.\.venv\Scripts\python.exe'
& $libraryPython -m pip install -r backend/requirements.txt
$env:PYTHONPATH = 'backend/src'
$env:PYTHONUTF8 = '1'
& $libraryPython backend/tests/stage2_smoke.py
```

脚本也使用第一阶段数据库表结构及已有 V1 快照验证自动迁移。Windows 删除使用 Shell 的 `IFileOperation`，收到已回收项的回调后才更新库内状态。[Windows Shell 回收完成回调](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ifileoperationprogresssink-postdeleteitem)

## 实测结果

2026-12-09 在 Windows 上以 Python 3.13.6、Uvicorn 0.56.0 和 pywin32 312 运行，后端使用合入后的检索实现。

| 验收项 | 实测结果 |
| --- | --- |
| 编辑元数据 | PATCH 后列表和详情均读到标题、作者、年份、关键词和摘要的更新值，版本号仍为 V1。`year: null` 可清空年份，非法字段和类型返回 422。检索和统计即时反映修改。 |
| 切换和读取 V1/V2 | 同步内容变化时返回 `versioned: 1`，再次同步返回零变化。历史列表保留 V1/V2 原件和第二页预览，检索只命中 V2 并返回对应版本和位置。 |
| 平台回收 | Windows 回收站可见专用临时 TXT。平台回收站显示该文献及两个版本，列表、详情、检索和统计按有效状态显示。重复删除返回 204。 |
| 删除冲突及失败 | 确认版本过期、原位置的内容被改动、原件被锁定时均返回 409。临时源文件和数据库状态保留。 |
| 整篇恢复及路径冲突 | 路径被其他内容占用时返回 409，占用文件和回收状态都保留。清空原路径后用最新快照恢复，V1/V2 全部可读。原路径已有同内容文件时直接关联。 |
| 系统移走原件 | 从临时资料目录移走已导入原件的子目录，实际调用同步返回 `trashed: 1`。恢复时重建子目录并写回快照。 |
| 暂时不可访问及扫描失败 | 临时移动绑定目录，或用目录占用某个已登记的原件路径，调用同步均返回 503。核对 SQLite 文献回收状态和版本摘要，均与同步前一致。 |
| CSV 单条回收和恢复 | 第一条编辑后按记录号 1 检索，旧摘要词不再命中。回收第一条后第二条仍可检索，CSV 内容保留。移走 CSV 后仍可恢复第一条。 |
| 检索交接、迁移和重启 | 检索智能体确认 `Database.search_records()` 提供同一读事务的有效当前版本。实测编辑、切版、回收、恢复后的检索、关联图及 UTF-8 CSV 导出。旧库迁移后重启，仍有 4 条有效文献、0 条回收记录，V1 快照可读，SQLite 外键检查通过。 |

第一阶段导入和检索实库验收已回归。现行 `test_search_*.py` 共 23 项通过。工作区中未跟踪的旧 `test_search.py` 与 `benchmark_search.py` 仍调用被替换的接口，全目录单测发现和该旧脚本会遇到兼容错误。
