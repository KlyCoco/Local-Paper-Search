"""Launch the standalone knowledge universe against a worktree-local SQLite database."""

import argparse
from contextlib import closing
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import time

from start_dev import http_ok, own_window_children, port_open

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "data" / "knowledge-universe"
FRONTEND_PORT = 5176
BACKEND_PORT = 8006
ENTRY = "/knowledge-universe.html"
API = "/api/v1/knowledge-universe"


def copy_snapshot(source: Path, target: Path):
    source = source.resolve(strict=True)
    try:
        target.touch(exist_ok=False)
    except FileExistsError as error:
        raise RuntimeError(f"An isolated database already exists at {target}. Choose another --database name.") from error
    try:
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as original:
            with closing(sqlite3.connect(target)) as isolated:
                original.backup(isolated)
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot-from", type=Path, help="Read-only SQLite source to copy on first run.")
    parser.add_argument("--database", default="library.sqlite3", help="Filename under data/knowledge-universe.")
    args = parser.parse_args()

    if not LOCAL.resolve().is_relative_to(ROOT):
        parser.error("The demo database directory must be inside the worktree.")
    target = (LOCAL / args.database).resolve()
    if target.parent != LOCAL.resolve() or target.suffix != ".sqlite3":
        parser.error("--database must name a .sqlite3 file under data/knowledge-universe.")
    for port in (FRONTEND_PORT, BACKEND_PORT):
        if port_open(port):
            raise RuntimeError(f"Port {port} is already in use.")
    frontend = ROOT / "frontend"
    source = ROOT / "backend" / "src"
    vite = frontend / "node_modules" / "vite" / "bin" / "vite.js"
    node = shutil.which("node")
    if not vite.is_file() or not node:
        raise RuntimeError("Install frontend dependencies with npm ci before starting the demo.")
    LOCAL.mkdir(parents=True, exist_ok=True)
    if args.snapshot_from:
        copy_snapshot(args.snapshot_from, target)

    env = os.environ.copy()
    env.update(PAPER_SEARCH_DB=str(target), VITE_API_BASE_URL="/api/v1",
               PAPER_SEARCH_BACKEND=f"http://127.0.0.1:{BACKEND_PORT}")
    own_window_children()
    commands = [
        ("backend", ROOT, [
            sys.executable, "-E", "-X", "utf8", "-m", "uvicorn",
            "paper_search.knowledge_universe_dev:create_knowledge_universe_app", "--factory",
            "--app-dir", str(source), "--host", "127.0.0.1", "--port", str(BACKEND_PORT),
        ]),
        ("frontend", frontend, [
            node, str(vite), "--config", "vite.universe.config.js",
            "--host", "127.0.0.1", "--port", str(FRONTEND_PORT), "--strictPort",
        ]),
    ]
    running = []
    try:
        for name, cwd, command in commands:
            path = LOCAL / (name + ".log")
            with path.open("wb") as log:
                process = subprocess.Popen(command, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT,
                                           stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
            running.append((name, process))
        deadline = time.monotonic() + 45
        ready = False
        while True:
            for name, process in running:
                if process.poll() is not None:
                    raise RuntimeError(f"{name} exited. See {LOCAL / (name + '.log')}")
            if not ready:
                ready = (http_ok(BACKEND_PORT, API) and http_ok(FRONTEND_PORT, ENTRY)
                         and http_ok(FRONTEND_PORT, API))
                if ready:
                    print(f"http://127.0.0.1:{FRONTEND_PORT}{ENTRY}\nSQLite: {target}", flush=True)
                elif time.monotonic() >= deadline:
                    raise RuntimeError(f"Startup timed out. See service logs under {LOCAL}")
            time.sleep(0.4)
    finally:
        for _, process in reversed(running):
            if process.poll() is None:
                process.terminate()
        for _, process in running:
            process.wait()


if __name__ == "__main__":
    try:
        run()
    except KeyboardInterrupt:
        pass
    except (OSError, RuntimeError, sqlite3.Error) as error:
        sys.exit(str(error))
