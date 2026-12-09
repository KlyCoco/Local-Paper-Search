"""Mount this router with prefix /api/v1 and an active-index reader."""

from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from ..services.export import export_csv
from ..services.index import SearchIndex
from ..services.search import SearchFilters, SearchQuery, search
from .errors import SearchRoute


def search_query(
    q: str = "",
    mode: Literal["fuzzy", "exact"] = "fuzzy",
    keyword: str = "",
    author: str = "",
    year_from: int | None = None,
    year_to: int | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> SearchQuery:
    return SearchQuery(q, mode, SearchFilters(keyword, author, year_from, year_to), page, page_size)


def create_search_router(read_index: Callable[[], SearchIndex]) -> APIRouter:
    router = APIRouter(route_class=SearchRoute, tags=["search"])

    @router.get("/search")
    def search_papers(query: Annotated[SearchQuery, Depends(search_query)]):
        return search(read_index(), query)

    @router.get(
        "/search/export",
        response_class=Response,
        responses={200: {"content": {"text/csv": {"schema": {"type": "string"}}}}},
    )
    def export_papers(query: Annotated[SearchQuery, Depends(search_query)]):
        return Response(
            export_csv(read_index(), query),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="search-results.csv"'},
        )

    return router
