"""Stream completed file operations from the existing import service."""

import json
from pathlib import PureWindowsPath

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StrictInt, ValidationError
from starlette.datastructures import UploadFile
from starlette.background import BackgroundTask

from paper_search.database import Database
from paper_search.errors import LibraryError
from paper_search.services.importer import MAX_DROPPED_BYTES, Importer, batch_result, count_items


class Selection(BaseModel):
    folder_id: StrictInt = Field(gt=0, le=2**63 - 1)
    relative_paths: list[str] = Field(min_length=1)


def create_import_progress_router(database: Database, importer: Importer) -> APIRouter:
    router = APIRouter(tags=["imports"])

    @router.post("/imports/progress")
    async def progress(request: Request):
        form = None
        if request.headers.get("content-type", "").startswith("multipart/form-data"):
            form = await request.form(max_files=50, max_fields=1)
            try:
                folder_id = int(form.get("folder_id", ""))
                files = form.getlist("files")
                if not 0 < folder_id <= 2**63 - 1 or not files or not all(isinstance(file, UploadFile) for file in files):
                    raise ValueError()
                tasks = [(PureWindowsPath(file.filename or "").name, file) for file in files]
            except (TypeError, ValueError) as error:
                await form.close()
                raise LibraryError("invalid_parameters", "请选择资料目录及要导入的文件") from error
        else:
            try:
                selection = Selection.model_validate(await request.json())
            except (ValueError, ValidationError) as error:
                raise LibraryError("invalid_parameters", "请选择资料目录及要导入的文件") from error
            folder_id = selection.folder_id
            tasks = [(path, path) for path in selection.relative_paths]
        try:
            await run_in_threadpool(database.get_folder, folder_id)
            batch = await run_in_threadpool(database.start_import, folder_id)
        except Exception:
            if form:
                await form.close()
            raise

        async def events():
            items = []
            counts = count_items([])
            total = len(tasks)
            for index, (name, value) in enumerate(tasks):
                yield json.dumps({"total": total, "done": index, "current": name, **counts}) + "\n"
                if isinstance(value, UploadFile):
                    data = await value.read(MAX_DROPPED_BYTES + 1)
                    results = await run_in_threadpool(importer.dropped, folder_id, name, data, batch)
                else:
                    results = await run_in_threadpool(importer.managed, folder_id, [value], batch=batch, skip_duplicates=True)
                items.extend(results)
                for status, count in count_items(results).items():
                    counts[status] += count
                yield json.dumps({"total": total, "done": index + 1, "current": None, **counts, "items": results}) + "\n"
            yield json.dumps({"result": batch_result(items)}) + "\n"

        return StreamingResponse(events(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store"},
                                 background=BackgroundTask(form.close) if form else None)

    return router
