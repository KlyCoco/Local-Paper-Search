"""Loopback-only HTTP host for Neon to test the retrieval routers with fixtures."""

import argparse
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from paper_search.api.benchmarks import create_benchmark_router
from paper_search.api.related import create_related_router
from paper_search.api.search import create_search_router
from paper_search.services.documents import load_samples
from paper_search.services.index import build_index
from paper_search.services.terms import TermAnalyzer

if __package__:
    from .generate_mock_data import generate_papers
else:
    from generate_mock_data import generate_papers

BACKEND = Path(__file__).resolve().parents[1]
DEFAULT_SAMPLE = BACKEND / "tests/fixtures/papers_300.json"


def create_app(sample: Path = DEFAULT_SAMPLE) -> FastAPI:
    analyzer = TermAnalyzer.from_file(BACKEND / "resources/synonyms.json")
    index = build_index(load_samples(sample), analyzer)
    app = FastAPI(title="样本检索联调")
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"http://(?:localhost|127\.0\.0\.1)(?::\d+)?",
        allow_methods=["GET", "POST"],
        expose_headers=["Content-Disposition"],
    )
    app.include_router(create_search_router(lambda: index), prefix="/api/v1")
    app.include_router(create_related_router(lambda: index), prefix="/api/v1")
    app.include_router(create_benchmark_router(analyzer, generate_papers), prefix="/api/v1")
    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", type=Path, default=DEFAULT_SAMPLE)
    parser.add_argument("--port", type=int, default=8011)
    args = parser.parse_args()
    uvicorn.run(create_app(args.sample), host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
