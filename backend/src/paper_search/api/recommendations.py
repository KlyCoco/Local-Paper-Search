from fastapi import APIRouter

from paper_search.database import Database
from paper_search.services.recommendations import Recommendations


def create_recommendations_router(database: Database) -> APIRouter:
    router = APIRouter(tags=["recommendations"])
    recommendations = Recommendations(database)

    @router.get("/recommendations")
    def read_recommendations():
        return recommendations.read()

    @router.post("/recommendations/refresh")
    def refresh_recommendations():
        return recommendations.refresh()

    return router
