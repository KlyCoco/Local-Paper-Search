"""Isolated demo app. Production can mount the module router in its API assembly."""

from fastapi import APIRouter

from paper_search.api.knowledge_universe import create_knowledge_universe_router
from paper_search.database import Database
from paper_search.main import create_app


def create_knowledge_universe_app(database: Database | None = None):
    database = database or Database()
    app = create_app(database)
    api = APIRouter(prefix="/api/v1")
    api.include_router(create_knowledge_universe_router(database))
    app.include_router(api)
    return app

