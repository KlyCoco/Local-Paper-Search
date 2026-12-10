"""Run the local library and its bundled frontend from a Windows executable."""

import argparse
import os
import socket
import sys
import webbrowser
from pathlib import Path
from threading import Thread

import uvicorn
from fastapi import HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from paper_search.database import Database
from paper_search.main import create_app


def data_directory() -> Path:
    if not getattr(sys, "frozen", False):
        return Path(__file__).resolve().parents[2] / "data"
    executable = Path(sys.executable).resolve().parent
    for directory in (executable, executable.parent):
        existing = directory / "data" / "library" / "library.sqlite3"
        if existing.is_file():
            return directory / "data"
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Local-Paper-Search"


def desktop_app(frontend: Path, database: Database):
    app = create_app(database)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.mount("/assets", StaticFiles(directory=frontend / "assets"), name="frontend-assets")

    @app.get("/{path:path}", include_in_schema=False)
    def frontend_page(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404)
        return FileResponse(frontend / "index.html", headers={"Cache-Control": "no-cache"})

    return app


class DesktopServer(uvicorn.Server):
    def __init__(self, config: uvicorn.Config, address: str, open_browser: bool):
        super().__init__(config)
        self.address = address
        self.open_browser = open_browser

    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        if self.started:
            print(f"本地文献库已启动：{self.address}\n关闭此窗口即可退出。", flush=True)
            if self.open_browser:
                Thread(target=webbrowser.open, args=(self.address,), daemon=True).start()


def main():
    parser = argparse.ArgumentParser(description="启动本地文献库")
    parser.add_argument("--port", type=int, default=0, help="指定本机端口，默认自动选择")
    parser.add_argument("--no-browser", action="store_true", help="仅启动服务")
    options = parser.parse_args()

    if getattr(sys, "frozen", False):
        frontend = Path(sys._MEIPASS) / "frontend"
    else:
        frontend = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    data = data_directory()
    local_feed_config = data / "rss-feeds.json"
    if local_feed_config.is_file():
        os.environ.setdefault("PAPER_SEARCH_RSS_FEEDS", str(local_feed_config))
    database = Database(Path(os.environ.get("PAPER_SEARCH_DB") or data / "library" / "library.sqlite3"))
    print(f"正在打开文献库：{database.path}", flush=True)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", options.port))
        port = listener.getsockname()[1]
        config = uvicorn.Config(desktop_app(frontend, database), host="127.0.0.1", port=port,
                                loop="asyncio", http="h11", ws="none", lifespan="on")
        server = DesktopServer(config, f"http://127.0.0.1:{port}/library", not options.no_browser)
        server.run(sockets=[listener])
        return 0 if server.started else 1


if __name__ == "__main__":
    raise SystemExit(main())
