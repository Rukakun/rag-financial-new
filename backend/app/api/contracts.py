"""HTTP 请求模型、公共错误与追踪标识。"""

import logging
from typing import Annotated
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StringConstraints
from pymongo.errors import PyMongoError
from starlette.exceptions import HTTPException
from starlette.datastructures import MutableHeaders

from app.security.session_service import InvalidCredentials

LOGGER = logging.getLogger(__name__)
Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
Password = Annotated[str, StringConstraints(min_length=1, max_length=128)]
NewPassword = Annotated[str, StringConstraints(min_length=12, max_length=128)]


class Input(BaseModel):
    """拒绝未声明字段。"""

    model_config = ConfigDict(extra="forbid")


class ApiError(Exception):
    """可安全向调用方显示的业务错误。"""

    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message


class TraceMiddleware:
    """在 ASGI 响应头写入追踪标识，正文按原顺序交给服务器。"""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        trace = uuid4().hex
        scope.setdefault("state", {})["trace_id"] = trace
        started = False

        async def traced(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                MutableHeaders(scope=message)["X-Trace-ID"] = trace
            await send(message)

        try:
            await self.app(scope, receive, traced)
        except Exception as error:
            if started:
                raise
            LOGGER.error("trace_id=%s error=%s", trace, type(error).__name__)
            response = JSONResponse(status_code=500, content={
                "trace_id": trace, "code": "INTERNAL_ERROR", "message": "服务处理失败。",
            })
            await response(scope, receive, traced)


def install_contracts(app: FastAPI) -> None:
    """为每个请求分配 Trace ID，统一错误并隐藏内部细节。"""
    app.add_middleware(TraceMiddleware)

    def error_response(request: Request, error: ApiError):
        headers = {"WWW-Authenticate": "Bearer"} if error.status == 401 else None
        return JSONResponse(status_code=error.status, headers=headers, content={
            "trace_id": request.state.trace_id, "code": error.code, "message": error.message,
        })

    app.add_exception_handler(ApiError, error_response)
    app.add_exception_handler(InvalidCredentials, lambda request, error: error_response(
        request, ApiError(401, "UNAUTHENTICATED", "登录信息无效或会话已失效。")))
    app.add_exception_handler(RequestValidationError, lambda request, error: error_response(
        request, ApiError(422, "INVALID_INPUT", "请求字段无效。")))
    app.add_exception_handler(PyMongoError, lambda request, error: error_response(
        request, ApiError(503, "DEPENDENCY_UNAVAILABLE", "权限数据服务暂时不可用。")))
    app.add_exception_handler(HTTPException, lambda request, error: error_response(
        request, ApiError(error.status_code, "NOT_FOUND" if error.status_code == 404 else "HTTP_ERROR",
                          "资源或请求方法不可用。")))
