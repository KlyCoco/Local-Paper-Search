"""Isolated benchmark route; the dataset path is supplied by the host."""

from pathlib import Path
from threading import Lock

from fastapi import APIRouter

from ..services.benchmark import run_benchmark
from ..services.terms import TermAnalyzer


def create_benchmark_router(analyzer: TermAnalyzer, dataset_path: Path) -> APIRouter:
    router = APIRouter(tags=["benchmarks"])
    benchmark_lock = Lock()

    @router.post("/benchmarks/search")
    def search_benchmark():
        with benchmark_lock:
            return run_benchmark(analyzer, dataset_path)

    return router
