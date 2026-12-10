import hashlib
from dataclasses import asdict
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

from paper_search.database import Database
from paper_search.errors import LibraryError
from paper_search.services.arxiv import download_arxiv_pdf
from paper_search.services.importer import Importer, batch_result


class ArxivDownload(BaseModel):
    identifier: Annotated[str, Field(min_length=1, max_length=512)]


def create_arxiv_router(database: Database, importer: Importer) -> APIRouter:
    router = APIRouter(tags=["arxiv"])

    def fetch(request: ArxivDownload):
        pdf, filename, metadata = download_arxiv_pdf(request.identifier)
        database.save_arxiv_download(hashlib.sha256(pdf).hexdigest(), asdict(metadata) | {"arxiv_doi": metadata.arxiv_doi})
        return pdf, filename

    @router.post("/arxiv/download", response_class=Response)
    def download(request: ArxivDownload):
        pdf, filename = fetch(request)
        return Response(pdf, media_type="application/pdf", headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename, safe='')}",
            "Cache-Control": "no-store",
        })

    @router.post("/arxiv/import")
    def import_arxiv(request: ArxivDownload):
        folder = database.selected_folder()
        if not folder:
            raise LibraryError("folder_required", "请先在文献管理中绑定资料目录", 409)
        folder_id = folder["folder_id"]
        database.get_folder(folder_id)
        pdf, filename = fetch(request)
        batch = database.start_import(folder_id)
        return batch_result(importer.dropped(folder_id, filename, pdf, batch))

    return router
