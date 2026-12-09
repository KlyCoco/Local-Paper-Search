"""在本地 JSON 上运行与基准 API 相同的精确检索对比。"""

import argparse
import json
import sys
from pathlib import Path


BACKEND = Path(__file__).resolve().parents[1]
DEFAULT_DATA = BACKEND.parent / "data/generated/papers_10000.json"
if __name__ == "__main__":
    sys.path.insert(0, str(BACKEND / "src"))

from paper_search.services.benchmark import run_benchmark
from paper_search.services.terms import TermAnalyzer


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA, help="模拟文献 JSON 路径")
    parser.add_argument("--repeats", type=int, default=31, help="每种方法每组查询的计时次数")
    args = parser.parse_args()
    analyzer = TermAnalyzer.from_file(BACKEND / "resources/synonyms.json")
    try:
        report = run_benchmark(analyzer, args.data, repetitions=args.repeats)
        with args.data.open(encoding="utf-8") as source:
            records = json.load(source)
        body_count = len({tuple(part["text"] for part in paper["text_segments"]) for paper in records})
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    summary = report | {"distinct_body_count": body_count, "repetitions": args.repeats}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if not all(item["same_ids"] for item in report["items"]):
        parser.exit(1, "精确检索命中编号集合不一致\n")


if __name__ == "__main__":
    main()
