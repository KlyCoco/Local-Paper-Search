"""API error envelope for independently mounted retrieval routers."""

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from ..services.search import InvalidSearchQuery


def error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


class SearchRoute(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()

        async def handle_with_errors(request: Request):
            try:
                return await handle(request)
            except InvalidSearchQuery as exc:
                return error_response(422, "invalid_query", str(exc))
            except RequestValidationError as exc:
                fields = ", ".join(dict.fromkeys(str(error["loc"][-1]) for error in exc.errors()))
                return error_response(422, "invalid_query", f"参数无效：{fields}")

        return handle_with_errors
