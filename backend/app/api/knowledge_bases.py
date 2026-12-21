"""维护知识库元数据及创建者管理权限。"""

from uuid import uuid4

from fastapi import APIRouter, Request
from pydantic import Field

from app.repositories.ingest_tasks import utc_now
from app.security.access_scope import ScopeDenied, calculate_scope
from .auth import Current
from .contracts import ApiError, Identifier, Input

router = APIRouter(prefix="/knowledge-bases")


class LibraryInput(Input):
    name: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=2000)
    graph_enabled: bool = False


def manage_library(request: Request, identity, kb_id: str):
    user = request.app.state.refresh_identity(identity)
    try:
        scope = calculate_scope(request.app.state.permissions, user, "manage", (kb_id,))
    except ScopeDenied:
        raise ApiError(404, "NOT_FOUND", "资源不可用。") from None
    return user, scope


@router.post("", status_code=201)
def create_library(body: LibraryInput, request: Request, identity: Current):
    app = request.app.state
    with app.account_lock:
        user = app.refresh_identity(identity)
        if user.role not in {"system_admin", "knowledge_admin"}:
            raise ApiError(403, "FORBIDDEN", "需要知识库管理权限。")
        kb_id = uuid4().hex
        row = {"id": kb_id, **body.model_dump(), "created_at": utc_now(), "can_manage": True}
        app.permissions.grants.insert_one({"_id": kb_id, "items": [
            {"subject_type": "user", "subject_id": user.id, "level": "manage"},
        ]})
        app.permissions.libraries.insert_one({"_id": kb_id, **row})
    return row


@router.put("/{kb_id}")
def update_library(kb_id: Identifier, body: LibraryInput, request: Request, identity: Current):
    app = request.app.state
    with app.account_lock:
        manage_library(request, identity, kb_id)
        app.permissions.libraries.update_one({"_id": kb_id}, {
            "$set": body.model_dump(), "$setOnInsert": {"created_at": utc_now()},
        }, upsert=True)
        row = app.permissions.libraries.find_one({"_id": kb_id}, {"_id": 0})
    return {**row, "id": kb_id, "can_manage": True}
