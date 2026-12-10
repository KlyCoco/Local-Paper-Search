import os
import stat
from pathlib import Path, PureWindowsPath
from threading import Lock

from paper_search.errors import LibraryError

EXTENSIONS = frozenset({".pdf", ".ppt", ".pptx", ".doc", ".docx", ".txt", ".csv", ".md", ".markdown"})
_picker_lock = Lock()


def canonical_path_key(path: str | Path) -> str:
    raw = Path(path)
    try:
        resolved = raw.resolve(strict=True)
    except OSError:
        resolved = raw
    return os.path.normcase(os.path.normpath(str(resolved)))


def folder_root(path: str | Path) -> Path:
    try:
        root = Path(path).resolve(strict=True)
        if not root.is_dir():
            raise NotADirectoryError(path)
        # stat alone can succeed on a directory the user cannot open.
        with os.scandir(root):
            pass
    except (OSError, RuntimeError, ValueError) as error:
        raise LibraryError("folder_unavailable", "资料目录不可访问", 503) from error
    return root


def resolve_source(root: Path, relative_path: str) -> Path:
    path = PureWindowsPath(relative_path)
    if (
        not path.parts or path.anchor or ".." in path.parts
        or any(":" in part or "\x00" in part for part in path.parts)
    ):
        raise LibraryError("invalid_relative_path", "请选择绑定目录内的相对文件路径")
    try:
        source = root.joinpath(*path.parts).resolve(strict=True)
        if not source.is_relative_to(root):
            raise LibraryError("outside_folder", "原件路径指向绑定目录外")
        if not source.is_file():
            raise LibraryError("not_a_file", "相对路径未指向普通文件")
    except FileNotFoundError as error:
        raise LibraryError("source_not_found", "原件不存在", 404) from error
    except (OSError, RuntimeError, ValueError) as error:
        raise LibraryError("source_unavailable", "原件不可访问", 409) from error
    return source


def managed_source_exists(root: Path, path: Path, *, make_parents: bool = False) -> bool:
    """Check the stored location, without following newly substituted links."""
    if folder_root(root) != root:
        raise LibraryError("folder_unavailable", "绑定目录已指向其他位置", 503)
    if not path.is_relative_to(root) or path == root:
        raise LibraryError("source_conflict", "原件位置与绑定目录冲突", 409)
    parent = root
    for name in path.relative_to(root).parts:
        child = parent / name
        try:
            try:
                info = child.lstat()
            except FileNotFoundError:
                # A successful parent scan distinguishes a missing entry from an offline directory.
                with os.scandir(parent) as entries:
                    present = any(os.path.normcase(entry.name) == os.path.normcase(name) for entry in entries)
                if present:
                    raise LibraryError("source_conflict", "原件路径在检查时发生变化，请刷新", 409)
                if not make_parents or child == path:
                    return False
                child.mkdir(exist_ok=True)
                info = child.lstat()
        except OSError as error:
            raise LibraryError("folder_unavailable", "原件所在目录无法扫描或写入", 503) from error
        expected = stat.S_ISREG(info.st_mode) if child == path else stat.S_ISDIR(info.st_mode)
        junction = getattr(info, "st_reparse_tag", None) == stat.IO_REPARSE_TAG_MOUNT_POINT
        if not expected or junction:
            raise LibraryError("source_conflict", "原件位置已被其他文件、目录或链接占用", 409)
        parent = child
    return True


def list_files(root: Path) -> list[str]:
    def raise_scan_error(error: OSError) -> None:
        raise error

    files = set()
    try:
        for directory, dirs, names in os.walk(root, onerror=raise_scan_error):
            base = Path(directory)
            dirs[:] = [name for name in dirs if not (base / name).is_junction()]
            for name in names:
                if Path(name).suffix.lower() not in EXTENSIONS:
                    continue
                try:
                    source = resolve_source(root, (base / name).relative_to(root).as_posix())
                except LibraryError:
                    continue
                if source.suffix.lower() in EXTENSIONS:
                    files.add(source.relative_to(root).as_posix())
    except OSError as error:
        raise LibraryError("folder_unavailable", "资料目录扫描失败", 503) from error
    return sorted(files, key=lambda name: (name.casefold(), name))


def pick_folder() -> str:
    with _picker_lock:
        try:
            import tkinter as tk
            from tkinter import filedialog

            window = tk.Tk()
            try:
                window.withdraw()
                window.attributes("-topmost", True)
                return filedialog.askdirectory(parent=window, mustexist=True, title="选择资料目录")
            finally:
                window.destroy()
        except (ImportError, RuntimeError) as error:
            raise LibraryError("folder_picker_unavailable", "无法打开本机文件夹选择器", 503) from error
        except tk.TclError as error:
            raise LibraryError("folder_picker_unavailable", "无法打开本机文件夹选择器", 503) from error
