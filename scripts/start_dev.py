"""Windows launcher for the development servers. No third-party launcher dependencies."""

import ctypes
import hashlib
import http.client
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import webbrowser
from ctypes import wintypes as win

ROOT = Path(__file__).resolve().parents[1]
BACKEND_PORT = 8000
FRONTEND_PORT = 5173
APP_URL = f"http://127.0.0.1:{FRONTEND_PORT}"
READINESS_PATH = "/api/v1/papers?page_size=1"
LOG_DIR = ROOT / "data" / "dev-logs"
CREATE_NO_WINDOW = subprocess.CREATE_NO_WINDOW


class BasicJobLimits(ctypes.Structure):
    _fields_ = [
        ("process_time", ctypes.c_longlong), ("job_time", ctypes.c_longlong), ("flags", win.DWORD),
        ("min_working_set", ctypes.c_size_t), ("max_working_set", ctypes.c_size_t), ("active", win.DWORD),
        ("affinity", ctypes.c_size_t), ("priority", win.DWORD), ("scheduling", win.DWORD),
    ]


class JobLimits(ctypes.Structure):
    _fields_ = [
        ("basic", BasicJobLimits), ("io", ctypes.c_ulonglong * 6),
        ("process_memory", ctypes.c_size_t), ("job_memory", ctypes.c_size_t),
        ("peak_process_memory", ctypes.c_size_t), ("peak_job_memory", ctypes.c_size_t),
    ]


def win_api(name, args, result):
    function = getattr(ctypes.WinDLL("kernel32", use_last_error=True), name)
    function.argtypes, function.restype = args, result
    return function


def own_window_children():
    """Attach before spawning, so even venv and Uvicorn descendants follow the window."""
    create = win_api("CreateJobObjectW", [ctypes.c_void_p, win.LPCWSTR], win.HANDLE)
    configure = win_api("SetInformationJobObject", [win.HANDLE, ctypes.c_int, ctypes.c_void_p, win.DWORD], win.BOOL)
    assign = win_api("AssignProcessToJobObject", [win.HANDLE, win.HANDLE], win.BOOL)
    current = win_api("GetCurrentProcess", [], win.HANDLE)
    job = create(None, None)
    limits = JobLimits()
    # Kill services on window close. The browser shell can explicitly leave the job.
    limits.basic.flags = 0x2000 | 0x0800  # KILL_ON_JOB_CLOSE | BREAKAWAY_OK
    if not job or not configure(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)) or not assign(job, current()):
        raise ctypes.WinError(ctypes.get_last_error())
    # Keep the non-inheritable handle open until Windows reclaims it on launcher exit.


def open_instance_lock():
    create = win_api("CreateMutexW", [ctypes.c_void_p, win.BOOL, win.LPCWSTR], win.HANDLE)
    name = hashlib.sha256(os.path.normcase(str(ROOT)).encode()).hexdigest()
    lock = create(None, False, f"Local\\PaperSearchDev-{name}")
    already_running = ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS
    if not lock:
        raise ctypes.WinError(ctypes.get_last_error())
    return already_running


def port_open(port):
    with socket.socket() as probe:
        probe.settimeout(0.25)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def http_ok(port, path, *, json_list=False):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=0.75)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        if response.status != 200:
            return False
        if json_list:
            result = json.loads(response.read())
            return isinstance(result, dict) and isinstance(result.get("items"), list)
        return True
    except (OSError, ValueError, http.client.HTTPException):
        return False
    finally:
        connection.close()


def wait_ready(processes=()):
    deadline = time.monotonic() + 35
    while time.monotonic() < deadline:
        for name, process in processes:
            if process.poll() is not None:
                raise RuntimeError(f"{name} exited with code {process.returncode}. See {LOG_DIR / (name + '.log')}")
        if (http_ok(BACKEND_PORT, READINESS_PATH, json_list=True)
                and http_ok(FRONTEND_PORT, "/@vite/client")
                and http_ok(FRONTEND_PORT, READINESS_PATH, json_list=True)):
            return
        time.sleep(0.3)
    raise RuntimeError(f"Startup timed out. Check {LOG_DIR} and the first startup window.")


def start_service(name, command, cwd, environment):
    with (LOG_DIR / f"{name}.log").open("wb") as log:
        return subprocess.Popen(command, cwd=cwd, env=environment, stdout=log, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)


def open_browser():
    if os.environ.get("PAPER_SEARCH_NO_BROWSER") == "1":
        return
    try:
        explorer = Path(os.environ["SystemRoot"]) / "explorer.exe"
        subprocess.Popen([str(explorer), APP_URL], creationflags=subprocess.CREATE_BREAKAWAY_FROM_JOB)
    except OSError:
        if not webbrowser.open(APP_URL):
            print(f"Open this address manually: {APP_URL}", flush=True)


def start():
    if Path(sys.prefix).resolve() != (ROOT / ".venv").resolve():
        raise RuntimeError(f"Use this project's Python environment via {ROOT / 'start_dev.bat'}")
    if open_instance_lock():
        wait_ready()
        print("This project's development servers are already running.")
        open_browser()
        return

    for port in (BACKEND_PORT, FRONTEND_PORT):
        if port_open(port):
            raise RuntimeError(f"Port {port} is occupied outside this launcher. Close that service before retrying.")
    source = ROOT / "backend" / "src"
    frontend = ROOT / "frontend"
    vite = frontend / "node_modules" / "vite" / "bin" / "vite.js"
    if not (source / "paper_search" / "main.py").is_file() or not (frontend / "vite.config.js").is_file():
        raise RuntimeError("Project source files are missing.")
    node = shutil.which("node.exe")
    packages = json.loads((frontend / "package.json").read_text(encoding="utf-8"))
    required = (*packages["dependencies"], "vite", "@vitejs/plugin-vue")
    if not node or not vite.is_file() or any(
        not (frontend / "node_modules" / name / "package.json").is_file() for name in required
    ):
        raise RuntimeError("Node.js or the existing frontend dependencies are missing.")
    if any(importlib.util.find_spec(name) is None for name in ("fastapi", "uvicorn")):
        raise RuntimeError("FastAPI or Uvicorn is missing in the project .venv.")

    environment = os.environ.copy()
    for key in ("PYTHONHOME", "PYTHONPATH"):
        environment.pop(key, None)
    environment.update(PAPER_SEARCH_BACKEND=f"http://127.0.0.1:{BACKEND_PORT}", VITE_API_BASE_URL="/api/v1")
    config = ROOT / "data" / "rss-feeds.json"
    if not environment.get("PAPER_SEARCH_RSS_FEEDS") and config.is_file():
        environment["PAPER_SEARCH_RSS_FEEDS"] = str(config)

    own_window_children()
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    processes = []
    try:
        backend = [sys.executable, "-E", "-X", "utf8", "-m", "uvicorn", "paper_search.main:app",
                   "--app-dir", str(source), "--host", "127.0.0.1", "--port", str(BACKEND_PORT),
                   "--reload", "--reload-dir", str(source)]
        processes.append(("backend", start_service("backend", backend, ROOT, environment)))
        web = [node, str(vite), "--host", "127.0.0.1", "--port", str(FRONTEND_PORT), "--strictPort"]
        processes.append(("frontend", start_service("frontend", web, frontend, environment)))
        wait_ready(processes)
        print(f"Source: {ROOT}\nFrontend: {APP_URL}\nBackend: http://127.0.0.1:{BACKEND_PORT}", flush=True)
        print(f"Logs: {LOG_DIR}\nClose this window or press Ctrl+C to stop both servers.", flush=True)
        open_browser()
        while True:
            for name, process in processes:
                if process.poll() is not None:
                    raise RuntimeError(f"{name} stopped. See {LOG_DIR / (name + '.log')}")
            time.sleep(0.5)
    finally:
        for _, process in reversed(processes):
            if process.poll() is None:
                process.terminate()


if __name__ == "__main__":
    try:
        start()
    except KeyboardInterrupt:
        print("\nDevelopment servers stopped.")
    except (RuntimeError, OSError) as error:
        print(f"\nStartup or service error: {error}", file=sys.stderr)
        sys.exit(1)
