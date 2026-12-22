"""补齐由 HTTP 公共中间件实现的 OpenAPI 契约。"""

from fastapi import FastAPI

from .contracts import ERROR_DESCRIPTIONS, string_header


def install_openapi(app: FastAPI) -> None:
    """保留 FastAPI 的路由与模型推导，统一声明追踪和公共错误。"""
    generate = app.openapi

    def openapi() -> dict:
        if app.openapi_schema is not None:
            return app.openapi_schema
        schema = generate()
        for path in schema["paths"].values():
            for operation in path.values():
                describe_responses(operation)
        schema["components"]["schemas"].pop("HTTPValidationError", None)
        schema["components"]["schemas"].pop("ValidationError", None)
        return schema

    app.openapi = openapi


def describe_responses(operation: dict) -> None:
    """使用真正序列化的错误体，替换 FastAPI 默认的输入错误模型。"""
    responses = operation["responses"]
    error_content = responses["500"]["content"]
    if "422" in responses:
        responses["422"] = {"description": ERROR_DESCRIPTIONS[422], "content": error_content}
    if operation.get("security") or "401" in responses:
        responses["401"] = {
            "description": ERROR_DESCRIPTIONS[401],
            "content": error_content,
            "headers": {"WWW-Authenticate": string_header("Bearer")},
        }
    for response in responses.values():
        response.setdefault("headers", {})["X-Trace-ID"] = {
            **string_header("本次请求的追踪标识。"), "required": True,
        }
