"""Related-document graphs over the active retrieval snapshot."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Path, Query

from ..services.index import SearchIndex
from ..services.related import related_papers
from .errors import SearchRoute, error_response


def create_related_router(read_index: Callable[[], SearchIndex]) -> APIRouter:
    router = APIRouter(route_class=SearchRoute, tags=["related"])

    @router.get("/papers/{paper_id}/related")
    def paper_neighbors(
        paper_id: Annotated[int, Path(ge=1)],
        limit: Annotated[int, Query(ge=1, le=50)] = 10,
    ):
        graph = related_papers(read_index(), paper_id, limit)
        if graph is None:
            return error_response(404, "paper_not_found", "文献不存在")
        return graph

    return router
