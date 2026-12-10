"""Per-paper outcomes from independently committed library operations."""

import logging
import sqlite3
from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StringConstraints

from paper_search.database import Database
from paper_search.errors import LibraryError
from paper_search.services.lifecycle import Lifecycle
from paper_search.services.terms import keyword_labels

logger = logging.getLogger(__name__)
PositiveID = Annotated[StrictInt, Field(ge=1, le=2**63 - 1)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class TrashTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paper_id: PositiveID
    expected_version: PositiveID


class TrashBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: Annotated[list[TrashTarget], Field(min_length=1, max_length=100)]


class KeywordBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paper_ids: Annotated[list[PositiveID], Field(min_length=1, max_length=100)]
    keywords: Annotated[list[Tag], Field(min_length=1)]


def run_batch(ids, operation):
    if len(set(ids)) != len(ids):
        raise LibraryError("invalid_parameters", "每篇文献在同一批中只能出现一次")
    results = []
    for paper_id in ids:
        try:
            result = operation(paper_id)
        except LibraryError as error:
            result = {"status": "failed", "code": error.code, "message": str(error)}
        except sqlite3.Error:
            logger.exception("Batch write failed for paper %s", paper_id)
            result = {"status": "failed", "code": "database_unavailable", "message": "文献库暂时不可用"}
        results.append({"paper_id": paper_id, **result})
    return {"items": results}


def create_paper_batch_router(database: Database, lifecycle: Lifecycle) -> APIRouter:
    router = APIRouter(prefix="/papers/batch")

    @router.post("/keywords")
    def append_keywords(batch: KeywordBatch):
        keywords = keyword_labels(batch.keywords)
        if not keywords:
            raise LibraryError("invalid_parameters", "至少需要一个非空标签")

        def append(paper_id):
            if database.append_keywords(paper_id, keywords):
                return {"status": "success", "message": "已追加标签"}
            return {"status": "skipped", "message": "已有全部标签"}

        return run_batch(batch.paper_ids, append)

    @router.post("/trash")
    def trash_papers(batch: TrashBatch):
        versions = {item.paper_id: item.expected_version for item in batch.items}
        messages = {"recycled": "原件已移入 Windows 回收站", "kept_shared": "已回收记录，共享原件已保留",
                    "record_only": "已回收记录，源文件已保留", "already_trashed": "文献已在回收站"}

        def trash(paper_id):
            action = lifecycle.delete(paper_id, versions[paper_id])
            return {"status": "skipped" if action == "already_trashed" else "success",
                    "original_action": action, "message": messages[action]}

        return run_batch([item.paper_id for item in batch.items], trash)

    return router
