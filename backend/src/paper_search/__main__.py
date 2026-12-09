import argparse
import json
from pathlib import Path

from paper_search.database import Database
from paper_search.errors import LibraryError


def main() -> None:
    parser = argparse.ArgumentParser(description="本地文献管理命令")
    subcommands = parser.add_subparsers(dest="command", required=True)
    bind_folder = subcommands.add_parser("bind-folder", help="为本机文献库绑定资料目录")
    bind_folder.add_argument("directory", type=Path)
    args = parser.parse_args()
    database = Database()
    try:
        database.initialize()
        print(json.dumps(database.bind_folder(args.directory), ensure_ascii=False))
    except LibraryError as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
