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


def install_contracts(app: FastAPI) -> None:
    """为每个请求分配 Trace ID，统一错误并隐藏内部细节。"""

    @app.middleware("http")
    async def trace_request(request: Request, call_next):
        request.state.trace_id = uuid4().hex
        try:
            response = await call_next(request)
        except Exception as error:
            LOGGER.error("trace_id=%s error=%s", request.state.trace_id, type(error).__name__)
            response = error_response(request, ApiError(500, "INTERNAL_ERROR", "服务处理失败。"))
        response.headers["X-Trace-ID"] = request.state.trace_id
        return response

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
