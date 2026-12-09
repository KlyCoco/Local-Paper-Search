import os
from collections.abc import Callable
from pathlib import Path

from paper_search.errors import LibraryError


def recycle_file(path: Path, verify: Callable[[], None]) -> None:
    if os.name != "nt":
        raise LibraryError("recycle_unavailable", "文件型文献需要 Windows 回收站", 503)
    try:
        import pythoncom
        import pywintypes
        from win32com.server.exception import COMException
        from win32com.server.policy import DesignatedWrapPolicy
        from win32com.shell import shell, shellcon
    except ImportError as error:
        raise LibraryError("recycle_unavailable", "Windows 回收站依赖 pywin32 无法加载", 503) from error

    class RecycleSink(DesignatedWrapPolicy):
        _com_interfaces_ = [shell.IID_IFileOperationProgressSink]
        _public_methods_ = ["PreDeleteItem", "PostDeleteItem"]

        def __init__(self):
            self._wrap_(self)
            self.problem = None
            self.recycled = False

        def PreDeleteItem(self, flags, item):
            try:
                if not flags & shellcon.TSF_DELETE_RECYCLE_IF_POSSIBLE:
                    raise LibraryError("recycle_unavailable", "Windows 无法回收此原件", 409)
                verify()
            except LibraryError as error:
                self.problem = error
                # Raising a COM error cancels the actual shell operation.
                raise COMException(desc=str(error), scode=-2147467259) from error  # E_FAIL

        def PostDeleteItem(self, flags, item, result, new_item):
            self.recycled = new_item is not None and not (result & 0x80000000)

    sink = RecycleSink()
    try:
        pythoncom.CoInitializeEx(pythoncom.COINIT_APARTMENTTHREADED)
        try:
            operation = pythoncom.CoCreateInstance(shell.CLSID_FileOperation, None,
                                                   pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IFileOperation)
            item = shell.SHCreateItemFromParsingName(str(path), None, shell.IID_IShellItem)
            flags = (shellcon.FOF_SILENT | shellcon.FOF_NOERRORUI | shellcon.FOF_NOCONFIRMATION
                     | 0x00080000 | 0x00100000)  # FOFX_RECYCLEONDELETE | FOFX_EARLYFAILURE
            operation.SetOperationFlags(flags)
            operation.DeleteItem(item, pythoncom.WrapObject(sink, shell.IID_IFileOperationProgressSink))
            result = operation.PerformOperations()
            if (result and result & 0x80000000) or operation.GetAnyOperationsAborted() or not sink.recycled:
                raise sink.problem or LibraryError("recycle_failed", "Windows 回收站未能接收原件", 409)
        finally:
            item = operation = None
            pythoncom.CoUninitialize()
    except pywintypes.com_error as error:
        raise sink.problem or LibraryError("recycle_failed", "Windows 回收站未能接收原件", 409) from error
