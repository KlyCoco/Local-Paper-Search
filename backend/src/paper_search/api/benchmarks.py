"""Isolated benchmark route; the fixture generator is injected by the host."""

from collections.abc import Callable
from threading import Lock

from fastapi import APIRouter

from ..services.benchmark import run_benchmark
from ..services.terms import TermAnalyzer


def create_benchmark_router(analyzer: TermAnalyzer, generate_records: Callable[[int, int], list[dict]]) -> APIRouter:
    router = APIRouter(tags=["benchmarks"])
    benchmark_lock = Lock()

    @router.post("/benchmarks/search")
    def search_benchmark():
        with benchmark_lock:
            return run_benchmark(analyzer, generate_records)

    return router
