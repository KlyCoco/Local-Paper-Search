"""Compatibility entry point; the universe API is registered in the main app."""

from paper_search.database import Database
from paper_search.main import create_app


def create_knowledge_universe_app(database: Database | None = None):
    return create_app(database)

