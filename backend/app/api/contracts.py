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


class Error(BaseModel):
    """SP-01 公共 HTTP 错误。"""

    trace_id: str
    code: str
    message: str


ERROR_DESCRIPTIONS = {
    400: "请求正文无法解析。",
    401: "登录信息无效或会话已失效。",
    403: "缺少操作权限、访问范围已撤销或请求来源不受信任。",
    404: "资源不可用。",
    409: "资源状态冲突或前台运行名额已占用。",
    413: "文件超过大小上限。",
    422: "请求字段、参数组合或数据范围无效。",
    500: "服务处理失败。",
    503: "依赖服务、审计或清理暂时不可用。",
}


def error_responses(*statuses: int) -> dict:
    """将路由实际可以返回的错误登记为公共响应。"""
    return {status: {"description": ERROR_DESCRIPTIONS[status], "model": Error} for status in statuses}


def string_header(description: str) -> dict:
    """声明 HTTP 字符串响应头。"""
    return {"description": description, "schema": {"type": "string"}}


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
