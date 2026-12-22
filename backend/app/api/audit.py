"""记录已接入 API 的认证、授权管理及业务读取结果。"""

import logging
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, FastAPI, Query, Request
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, BaseModel
from pymongo.errors import PyMongoError
from starlette.concurrency import run_in_threadpool

from .auth import Admin
from .contracts import ApiError, Identifier, error_responses

router = APIRouter()
LOGGER = logging.getLogger(__name__)

ACTIONS = frozenset({
    "login", "refresh", "logout", "change_password", "create_user", "update_user", "reset_password",
    "create_group", "rename_group", "delete_group", "replace_grants", "replace_document_rule",
    "get_grants", "get_document_rule", "list_libraries", "list_documents", "read_document",
    "read_chunks", "query_documents", "list_events", "list_users", "list_groups",
    "create_library", "update_library", "delete_library", "upload_document", "get_task", "cancel_task",
    "delete_document", "reindex", "read_original", "read_asset", "run_experiment",
    "create_conversation", "list_conversations", "list_turns", "delete_conversation", "ask_stream",
})


class AuditEvent(BaseModel):
    user_id: str | None
    action: str
    object_ids: list[str]
    status: int
    time: datetime
    trace_id: str


class AuditPage(BaseModel):
    items: list[AuditEvent]
    total: int


def save_event(request: Request, status: int) -> None:
    """只保留对象标识和结果，排除请求正文、凭据与响应内容。"""
    route = request.scope.get("route")
    action = getattr(route, "name", None)
    if action not in ACTIONS:
        return
    object_ids = getattr(request.state, "audit_objects", [])
    object_ids.extend(str(value)[:128] for key, value in request.path_params.items() if key.endswith("_id"))
    event = AuditEvent(
        user_id=getattr(request.state, "actor_id", None), action=action, object_ids=object_ids,
        status=status, time=datetime.now(UTC), trace_id=request.state.trace_id,
    )
    request.app.state.db.rag_demo_audit_events.insert_one(event.model_dump())


class AuditUnavailable(Exception):
    """审计失败，停止尚未发送的业务响应。"""


class AuditMiddleware:
    """先记录响应状态，直接转发各帧以保留流式背压。"""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope)

        async def audited(message):
            if message["type"] == "http.response.start":
                try:
                    await run_in_threadpool(save_event, request, message["status"])
                except PyMongoError:
                    LOGGER.error("trace_id=%s stage=audit code=DEPENDENCY_UNAVAILABLE", request.state.trace_id)
                    if message["status"] < 400:
                        raise AuditUnavailable from None
            await send(message)

        try:
            await self.app(scope, receive, audited)
        except AuditUnavailable:
            trace = request.state.trace_id
            response = JSONResponse(status_code=503, headers={"X-Trace-ID": trace}, content={
                "trace_id": trace, "code": "DEPENDENCY_UNAVAILABLE", "message": "审计服务暂时不可用。",
            })
            await response(scope, receive, send)


def install_audit(app: FastAPI) -> None:
    """安装审计中间件。"""
    app.add_middleware(AuditMiddleware)


@router.get("/audit-events", responses=error_responses(403))
def list_events(
    request: Request, admin: Admin, user_id: Identifier | None = None, action: Identifier | None = None,
    trace_id: Identifier | None = None, since: AwareDatetime | None = None, until: AwareDatetime | None = None,
    offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> AuditPage:
    if since and until and since > until:
        raise ApiError(422, "INVALID_INPUT", "起始时间不得晚于结束时间。")
    filters = {key: value for key, value in (
        ("user_id", user_id), ("action", action), ("trace_id", trace_id),
    ) if value is not None}
    if since or until:
        filters["time"] = {key: value for key, value in (("$gte", since), ("$lte", until)) if value is not None}
    events = request.app.state.db.rag_demo_audit_events
    rows = events.find(filters).sort([("time", -1), ("_id", -1)]).skip(offset).limit(limit)
    items = []
    for row in rows:
        row["time"] = row["time"].astimezone(UTC) if row["time"].tzinfo else row["time"].replace(tzinfo=UTC)
        items.append(AuditEvent.model_validate(row))
    return AuditPage(items=items, total=events.count_documents(filters))
