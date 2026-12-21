"""按实时访问范围列出和读取已发布 TXT 文档。"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel

from app.security.access_scope import AccessScope, ScopeDenied, calculate_scope
from app.security.session_service import Identity
from .auth import Current
from .contracts import ApiError, Identifier
from .knowledge_bases import manage_library

router = APIRouter()


class Document(BaseModel):
    knowledge_base_id: str
    document_id: str
    filename: str
    chunk_count: int = 0
    task_id: str | None = None
    parser: str = "auto"
    error_code: str | None = None
    status: str
    warnings: list[str] = []
    graph_ready: bool = False
    company: str = ""
    year: int | None = None
    document_type: str = ""


class KnowledgeBase(BaseModel):
    id: str
    can_manage: bool
    name: str = ""
    description: str = ""
    graph_enabled: bool = False


class Chunk(BaseModel):
    chunk_id: str
    ordinal: int
    paragraph: int
    start_line: int
    end_line: int
    text: str
    page: int | None = None
    section: str | None = None
    asset_id: str | None = None
    search_text: str | None = None
    figure_kind: str | None = None
    figure_title: str | None = None


class DocumentPage(BaseModel):
    items: list[Document]
    total: int


class ChunkPage(BaseModel):
    items: list[Chunk]
    total: int


def scope_for(request: Request, identity: Identity, kb_ids: tuple[str, ...]) -> AccessScope:
    """以当前账号及会话重新计算范围。"""
    with request.app.state.account_lock:
        user = request.app.state.refresh_identity(identity)
        try:
            return calculate_scope(request.app.state.permissions, user, "read", kb_ids)
        except ScopeDenied:
            raise ApiError(404, "NOT_FOUND", "资源不可用。") from None


def require_same_access(request: Request, identity: Identity, initial: AccessScope) -> None:
    """发现初始范围中任一文档已失权时中止请求。"""
    try:
        current = scope_for(request, identity, initial.kb_ids)
    except ApiError as error:
        if error.code == "NOT_FOUND":
            raise ApiError(403, "ACCESS_REVOKED", "访问范围已撤销。") from None
        raise
    if any(not docs.issubset(current.document_ids[kb]) for kb, docs in initial.document_ids.items()):
        raise ApiError(403, "ACCESS_REVOKED", "访问范围已撤销。")


def _available_document(request: Request, identity: Identity, document_id: str, kb_id: str | None):
    """只在可见候选内处理跨库重复 ID。"""
    query = {"status": "READY", "document_id": document_id}
    if kb_id is not None:
        query["knowledge_base_id"] = kb_id
    visible = []
    for row in request.app.state.permissions.publications.find(query):
        kb = row["knowledge_base_id"]
        try:
            scope = scope_for(request, identity, (kb,))
        except ApiError as error:
            if error.code != "NOT_FOUND":
                raise
            continue
        if document_id in scope.document_ids[kb]:
            visible.append((row, AccessScope(scope.user_id, scope.action, (kb,), {kb: frozenset({document_id})})))
    if not visible:
        raise ApiError(404, "NOT_FOUND", "资源不可用。")
    if len(visible) > 1:
        raise ApiError(409, "INVALID_STATE", "存在多个可见文档，请指定 kb_id。")
    return visible[0]


@router.get("/knowledge-bases", response_model_exclude_unset=True)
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


@router.get("/knowledge-bases/{kb_id}/documents")
def list_documents(kb_id: Identifier, request: Request, identity: Current,
                   offset: Annotated[int, Query(ge=0)] = 0,
                   limit: Annotated[int, Query(ge=1, le=100)] = 30) -> DocumentPage:
    app = request.app.state
    with app.account_lock:
        scope = scope_for(request, identity, (kb_id,))
        query = {"knowledge_base_id": kb_id, "status": "READY",
                 "document_id": {"$in": sorted(scope.document_ids[kb_id])}}
        records = list(app.permissions.publications.find(query))
        if can_manage(request, identity, kb_id):
            records.extend(unpublished_records(app, {"knowledge_base_id": kb_id}))
        records.sort(key=lambda row: ((row.get("created_at") or datetime.min).replace(tzinfo=None), row["document_id"]),
                     reverse=True)
        return DocumentPage(items=[document_result(app, row) for row in records[offset:offset + limit]],
                            total=len(records))


@router.get("/documents/{document_id}")
def read_document(document_id: Identifier, request: Request, identity: Current,
                  kb_id: Identifier | None = None) -> Document:
    app = request.app.state
    with app.account_lock:
        row = document_for_detail(request, identity, document_id, kb_id)
        return document_result(app, row)


def can_manage(request, identity, kb_id):
    try:
        manage_library(request, identity, kb_id)
    except ApiError as error:
        if error.code != "NOT_FOUND":
            raise
        return False
    return True


def unpublished_records(app, query):
    tasks = app.ingest_tasks.rows.find({**query, "status": {"$ne": "COMPLETED"}})
    for row in tasks:
        key = {"kb": row["knowledge_base_id"], "doc": row["document_id"]}
        if not app.db.rag_demo_deletions.find_one({"_id": key}):
            yield row


def document_for_detail(request, identity, document_id, kb_id):
    try:
        row, _ = _available_document(request, identity, document_id, kb_id)
    except ApiError as error:
        if error.code != "NOT_FOUND":
            raise
        query = {"document_id": document_id, **({"knowledge_base_id": kb_id} if kb_id else {})}
        for candidate in unpublished_records(request.app.state, query):
            if can_manage(request, identity, candidate["knowledge_base_id"]):
                return candidate
        raise
    return row


def document_result(app, row):
    task = app.ingest_tasks.rows.find_one({"_id": row.get("task_id")}) or row
    parser = task.get("options", {}).get("parser", "auto")
    if parser == "auto" and row["filename"].lower().endswith(".pdf"):
        parser = "pymupdf"
    library = app.permissions.libraries.find_one({"_id": row["knowledge_base_id"]}) or {}
    return Document.model_validate({**row, "parser": parser,
                                   "graph_ready": row.get("graph_ready", False) and library.get("graph_enabled", True)})


@router.get("/documents/{document_id}/chunks", response_model_exclude_unset=True)
def read_chunks(document_id: Identifier, request: Request, identity: Current,
                kb_id: Identifier | None = None, offset: Annotated[int, Query(ge=0)] = 0,
                limit: Annotated[int, Query(ge=1, le=100)] = 30) -> ChunkPage:
    row = document_for_detail(request, identity, document_id, kb_id)
    if row["status"] != "READY":
        raise ApiError(409, "INVALID_STATE", "文档尚未发布。")
    _, scope = _available_document(request, identity, document_id, kb_id)
    allow_enhanced = can_manage(request, identity, row["knowledge_base_id"])
    query = {key: row[key] for key in ("task_id", "knowledge_base_id", "document_id")}
    chunks = request.app.state.db.rag_demo_txt_chunks
    projection = None if allow_enhanced else {"search_text": 0}
    rows = chunks.find(query, projection).sort("ordinal", 1).skip(offset).limit(limit)
    result = ChunkPage(items=[Chunk.model_validate(item) for item in rows],
                       total=chunks.count_documents(query))
    require_same_access(request, identity, scope)
    if allow_enhanced and not can_manage(request, identity, row["knowledge_base_id"]):
        raise ApiError(403, "ACCESS_REVOKED", "访问范围已撤销。")
    return result
