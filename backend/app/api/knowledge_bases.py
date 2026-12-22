"""维护知识库元数据及创建者管理权限。"""

from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.repositories.ingest_tasks import utc_now
from app.security.access_scope import ScopeDenied, calculate_scope, check_library_grants
from .auth import Current
from .contracts import ApiError, Identifier, Input, error_responses

router = APIRouter(prefix="/knowledge-bases")


class KnowledgeBase(BaseModel):
    id: str
    can_manage: bool
    name: str = ""
    description: str = ""
    graph_enabled: bool = False
    status: str = "ACTIVE"


class SavedKnowledgeBase(KnowledgeBase):
    created_at: datetime | None = None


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


@router.post("", status_code=201, responses={**error_responses(403), 201: {"model": SavedKnowledgeBase}})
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


@router.put("/{kb_id}", responses={**error_responses(404), 200: {"model": SavedKnowledgeBase}})
def update_library(kb_id: Identifier, body: LibraryInput, request: Request, identity: Current):
    app = request.app.state
    with app.account_lock:
        manage_library(request, identity, kb_id)
        app.permissions.libraries.update_one({"_id": kb_id}, {
            "$set": body.model_dump(), "$setOnInsert": {"created_at": utc_now()},
        }, upsert=True)
        row = app.permissions.libraries.find_one({"_id": kb_id}, {"_id": 0})
    return {**row, "id": kb_id, "can_manage": True}


@router.get("", response_model_exclude_unset=True)
def list_libraries(request: Request, identity: Current) -> list[KnowledgeBase]:
    with request.app.state.account_lock:
        user = request.app.state.refresh_identity(identity)
        policy = request.app.state.permissions
        visible = []
        libraries = list(policy.libraries.find().sort("created_at", -1))
        known = {row["_id"] for row in libraries}
        legacy = policy.publications.distinct("knowledge_base_id", {"status": "READY"})
        libraries.extend({"_id": kb} for kb in sorted(set(legacy) - known))
        for row in libraries:
            kb = row["_id"]
            metadata = {key: row[key] for key in ("name", "description", "graph_enabled") if key in row}
            if row.get("deleting"):
                if not row.get("deleted") and can_view_deleting_library(policy, user, kb):
                    visible.append(KnowledgeBase(id=kb, can_manage=True, status="DELETING", **metadata))
                continue
            try:
                calculate_scope(policy, user, "read", (kb,))
            except ScopeDenied:
                continue
            try:
                calculate_scope(policy, user, "manage", (kb,))
            except ScopeDenied:
                visible.append(KnowledgeBase(id=kb, can_manage=False, **metadata))
            else:
                visible.append(KnowledgeBase(id=kb, can_manage=True, **metadata))
        return visible


def can_view_deleting_library(policy, user, kb_id):
    if user.role == "system_admin":
        return True
    try:
        check_library_grants(policy, user, policy.active_subjects(user), "manage", kb_id)
    except ScopeDenied:
        return False
    return True
