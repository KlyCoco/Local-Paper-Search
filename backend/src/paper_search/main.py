import json
import logging
import sqlite3
import sys
from contextlib import asynccontextmanager
from pathlib import Path as FilePath
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, FastAPI, Path, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StringConstraints, ValidationError, with_config
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException
from typing_extensions import TypedDict

from paper_search.api.arxiv import create_arxiv_router
from paper_search.api.benchmarks import create_benchmark_router
from paper_search.api.import_progress import create_import_progress_router
from paper_search.api.knowledge_universe import create_knowledge_universe_router
from paper_search.api.recommendations import create_recommendations_router
from paper_search.api.paper_batches import create_paper_batch_router
from paper_search.api.related import create_related_router
from paper_search.api.search import create_search_router
from paper_search.api.stats import create_stats_router
from paper_search.database import Database
from paper_search.errors import LibraryError
from paper_search.services.extraction import MAX_PREVIEW_SCALE, MIN_PREVIEW_SCALE, render_preview
from paper_search.services.folders import pick_folder
from paper_search.services.importer import Importer, batch_result, folder_inventory
from paper_search.services.index_state import DatabaseIndexState
from paper_search.services.lifecycle import Lifecycle
from paper_search.services.metadata_backfill import MetadataBackfill
from paper_search.services.terms import TermAnalyzer

MAX_ID = 2**63 - 1
PositivePath = Annotated[int, Path(ge=1, le=MAX_ID)]
PositivePage = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]
logger = logging.getLogger(__name__)
BACKEND = FilePath(sys._MEIPASS) / "backend" if getattr(sys, "frozen", False) else FilePath(__file__).resolve().parents[2]
SEARCH_SYNONYMS = BACKEND / "resources/synonyms.json"
BENCHMARK_DATASET = BACKEND.parent / "data/generated/papers_10000.json"


class ManagedImport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    folder_id: Annotated[StrictInt, Field(ge=1, le=MAX_ID)]
    relative_paths: Annotated[list[Annotated[str, Field(min_length=1)]], Field(min_length=1)]


class MetadataCompletion(BaseModel):
    paper_ids: list[Annotated[StrictInt, Field(ge=1, le=MAX_ID)]] | None = None
    external: bool = False


@with_config(ConfigDict(extra="forbid", strict=True))
class MetadataPatch(TypedDict, total=False):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    authors: list[str]
    year: Annotated[int, Field(ge=1, le=9999)] | None
    keywords: list[str]
    abstract: str


def error_response(status: int, code: str, message: str, headers: dict | None = None) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status, headers=headers)


def create_app(database: Database | None = None) -> FastAPI:
    database = database or Database()
    importer = Importer(database)
    metadata_backfill = MetadataBackfill(database)
    lifecycle = Lifecycle(database)
    analyzer = TermAnalyzer.from_file(SEARCH_SYNONYMS)

    index_state = DatabaseIndexState(database.search_revision, database.search_snapshot, analyzer)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await run_in_threadpool(database.initialize)
        yield

    app = FastAPI(title="本地文献管理系统", lifespan=lifespan)
    api = APIRouter(prefix="/api/v1")

    @app.exception_handler(LibraryError)
    async def library_error(_: Request, error: LibraryError):
        return error_response(error.status, error.code, str(error))

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, error: RequestValidationError):
        location = ".".join(map(str, error.errors()[0]["loc"][1:]))
        return error_response(422, "invalid_parameters", f"请求参数无效：{location}")

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, error: HTTPException):
        return error_response(error.status_code, "http_error", str(error.detail), error.headers)

    @app.exception_handler(sqlite3.Error)
    async def database_error(_: Request, error: sqlite3.Error):
        logger.error("SQLite operation failed", exc_info=error)
        return error_response(503, "database_unavailable", "文献库暂时不可用")

    @api.post("/folders/select", responses={204: {"description": "用户取消选择"}})
    def select_folder():
        selected = pick_folder()
        if not selected:
            return Response(status_code=204)
        return database.bind_folder(selected)

    @api.get("/folders/{folder_id}/files")
    def folder_files(folder_id: PositivePath):
        return {"items": folder_inventory(database, folder_id)}

    @api.get("/folders/selected")
    def selected_folder():
        return database.selected_folder()

    @api.get("/imports")
    def import_history(page: PositivePage = 1, page_size: PageSize = 20,
                       folder_id: Annotated[int | None, Query(ge=1, le=MAX_ID)] = None):
        history = database.import_history(folder_id, page, page_size)
        history["items"] = [batch | batch_result(batch["items"]) for batch in history["items"]]
        return history

    @api.post("/folders/{folder_id}/sync")
    def sync_folder(folder_id: PositivePath):
        return lifecycle.sync(folder_id)

    @api.post("/papers/import", openapi_extra={"requestBody": {"required": True, "content": {
        "application/json": {"schema": ManagedImport.model_json_schema()},
        "multipart/form-data": {"schema": {"type": "object", "required": ["files"], "properties": {
            "files": {"type": "array", "items": {"type": "string", "format": "binary"}},
        }}},
    }}})
    async def import_papers(request: Request):
        content_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
        if content_type == "application/json":
            try:
                payload = ManagedImport.model_validate(await request.json())
            except (json.JSONDecodeError, UnicodeDecodeError, ValidationError) as error:
                raise LibraryError("invalid_parameters", "请提供正整数 folder_id 和非空的 relative_paths 数组") from error
            items = await run_in_threadpool(importer.managed, payload.folder_id, payload.relative_paths)
            return batch_result(items)
        if content_type == "multipart/form-data":
            items = []
            try:
                async with request.form() as form:
                    uploads = form.getlist("files")
                    if not uploads or any(not isinstance(upload, UploadFile) for upload in uploads):
                        raise LibraryError("invalid_parameters", "请通过 multipart 的 files 字段上传文件")
                    batch = await run_in_threadpool(database.start_import)
                    for upload in uploads:
                        results = await run_in_threadpool(importer.upload, upload.filename or "", await upload.read())
                        await run_in_threadpool(database.record_import, batch, None, None, results)
                        items.extend(results)
            except HTTPException as error:
                raise LibraryError("invalid_parameters", "无法读取 multipart 上传内容") from error
            return batch_result(items)
        raise LibraryError("invalid_parameters", "导入请求须使用 JSON 或 multipart/form-data")

    @api.get("/papers")
    def papers(page: PositivePage = 1, page_size: PageSize = 20, q: Annotated[str, Query(max_length=200)] = "",
               kind: Literal["file", "record"] | None = None, keyword: str | None = None, author: str | None = None,
               year: int | None = None, file_type: str | None = None, related_keyword: str | None = None):
        return database.list_papers(page, page_size, q, kind, keyword=keyword, author=author, year=year,
                                    file_type=file_type, related_keyword=related_keyword)

    @api.post("/papers/metadata/backfill")
    def backfill_metadata(options: MetadataCompletion):
        return metadata_backfill.run(set(options.paper_ids) if options.paper_ids is not None else None, options.external)

    @api.get("/papers/{paper_id}")
    def paper(paper_id: PositivePath):
        return database.detail(paper_id)

    @api.patch("/papers/{paper_id}")
    def patch_paper(paper_id: PositivePath, patch: MetadataPatch):
        return database.patch_metadata(paper_id, patch)

    @api.delete("/papers/{paper_id}", status_code=204, response_class=Response)
    def delete_paper(paper_id: PositivePath, expected_version: Annotated[int | None, Query(ge=1, le=MAX_ID)] = None):
        lifecycle.delete(paper_id, expected_version)
        return Response(status_code=204)

    @api.get("/trash")
    def trash(page: PositivePage = 1, page_size: PageSize = 20):
        return database.list_trash(page, page_size)

    @api.post("/trash/{paper_id}/restore")
    def restore_paper(paper_id: PositivePath):
        return lifecycle.restore(paper_id)

    def download_snapshot(paper_id: int, version: int | None = None) -> Response:
        name, content = database.snapshot(paper_id, version)
        return Response(content, media_type="application/octet-stream",
                        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name, safe='')}"})

    @api.get("/papers/{paper_id}/file")
    def current_file(paper_id: PositivePath):
        return download_snapshot(paper_id)

    @api.get("/papers/{paper_id}/versions")
    def versions(paper_id: PositivePath):
        return database.history(paper_id)

    @api.get("/papers/{paper_id}/versions/{version}/file")
    def version_file(paper_id: PositivePath, version: PositivePath):
        return download_snapshot(paper_id, version)

    @api.get("/papers/{paper_id}/versions/{version}/preview", response_class=Response,
             responses={200: {"content": {"image/png": {"schema": {"type": "string", "format": "binary"}}}}})
    def preview(paper_id: PositivePath, version: PositivePath, page: PositivePage = 1,
                scale: Annotated[float | None, Query(ge=MIN_PREVIEW_SCALE, le=MAX_PREVIEW_SCALE)] = None):
        pdf = database.preview(paper_id, version, page)
        return Response(render_preview(pdf, page, scale), media_type="image/png",
                        headers={"Cache-Control": "private, max-age=300"})

    api.include_router(create_paper_batch_router(database, lifecycle))
    api.include_router(create_search_router(index_state.read_index))
    api.include_router(create_related_router(index_state.read_index))
    api.include_router(create_stats_router(database))
    api.include_router(create_knowledge_universe_router(database))
    api.include_router(create_recommendations_router(database, analyzer))
    api.include_router(create_arxiv_router(database, importer))
    api.include_router(create_import_progress_router(database, importer))
    api.include_router(create_benchmark_router(analyzer, BENCHMARK_DATASET))
    app.include_router(api)
    return app


app = create_app()
