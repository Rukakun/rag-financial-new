"""按管理范围撤销文档或库的可见性，再清理独占资源。"""

import logging

from fastapi import APIRouter, Request, Response

from app.repositories.ingest_cleanup import mark_document, purge_document, revoke_document
from app.security.access_scope import ScopeDenied, check_library_grants
from .auth import Current
from .contracts import ApiError, Identifier, error_responses
from .knowledge_bases import manage_library

router = APIRouter()
LOGGER = logging.getLogger(__name__)


def unavailable():
    return ApiError(404, "NOT_FOUND", "资源不可用。")


def deletion_candidate(request, identity, document_id, kb_id):
    """在已授权的候选内处理旧数据可能重复的 ID。"""
    app = request.app.state
    lookup = {"document_id": document_id}
    if kb_id is not None:
        lookup["knowledge_base_id"] = kb_id
    user = app.refresh_identity(identity)
    records = {row["knowledge_base_id"]: row for row in app.ingest_tasks.rows.find(lookup)}
    records.update((row["knowledge_base_id"], row) for row in app.permissions.publications.find({
        **lookup, "status": "READY",
    }))
    tombstones = {row["knowledge_base_id"]: row for row in app.db.rag_demo_deletions.find(lookup)}
    allowed = []
    for kb, row in {**records, **tombstones}.items():
        if kb in tombstones:
            if row["actor_id"] == user.id:
                allowed.append(row)
            continue
        try:
            _, scope = manage_library(request, identity, kb)
        except ApiError as error:
            if error.code == "NOT_FOUND":
                continue
            raise
        if "vector_collection" not in row or document_id in scope.document_ids[kb]:
            allowed.append(row)
    if not allowed:
        raise unavailable()
    if len(allowed) != 1:
        raise ApiError(409, "INVALID_STATE", "存在多个可见文档，请指定 kb_id。")
    row = allowed[0]
    if "actor_id" in row:
        revoke_document(app, row)
        return row
    return mark_document(app, row, user.id)


@router.delete("/documents/{document_id}", status_code=204, responses=error_responses(404, 409))
def delete_document(document_id: Identifier, request: Request, identity: Current, kb_id: Identifier | None = None):
    app = request.app.state
    with app.account_lock:
        target = deletion_candidate(request, identity, document_id, kb_id)
    purge_targets(app, (target,))
    return Response(status_code=204)


def ensure_library_delete_access(request, identity, kb_id):
    app = request.app.state
    user = app.refresh_identity(identity)
    library = app.permissions.libraries.find_one({"_id": kb_id})
    if not library or not library.get("deleting"):
        _, scope = manage_library(request, identity, kb_id)
        if not set(app.permissions.ready_docs(kb_id)).issubset(scope.document_ids[kb_id]):
            raise unavailable()
        return user
    if library.get("deleted"):
        if library.get("deleted_by") != user.id:
            raise unavailable()
        return user
    if user.role != "system_admin":
        try:
            check_library_grants(app.permissions, user, app.permissions.active_subjects(user), "manage", kb_id)
        except ScopeDenied:
            raise unavailable() from None
    return user


def mark_library(request, identity, kb_id):
    app = request.app.state
    user = ensure_library_delete_access(request, identity, kb_id)
    app.permissions.libraries.update_one({"_id": kb_id}, {
        "$set": {"deleting": True}, "$setOnInsert": {"deleted_by": user.id},
    }, upsert=True)
    app.permissions.libraries.update_one({"_id": kb_id, "deleted_by": {"$exists": False}},
                                         {"$set": {"deleted_by": user.id}})
    query = {"knowledge_base_id": kb_id}
    documents = {row["document_id"]: row for row in app.ingest_tasks.rows.find(query)}
    publications = {row["document_id"]: row for row in app.permissions.publications.find(query)}
    for row in {**documents, **publications}.values():
        mark_document(app, row, user.id)
    return tuple(app.db.rag_demo_deletions.find({**query, "status": "DELETING"}))


@router.delete("/knowledge-bases/{kb_id}", status_code=204, responses=error_responses(404))
def delete_library(kb_id: Identifier, request: Request, identity: Current):
    app = request.app.state
    with app.account_lock:
        targets = mark_library(request, identity, kb_id)
    purge_targets(app, targets)
    with app.account_lock:
        app.permissions.rules.delete_many({"_id.kb": kb_id})
        app.permissions.grants.delete_one({"_id": kb_id})
        app.permissions.libraries.update_one({"_id": kb_id}, {"$set": {"deleted": True}})
    return Response(status_code=204)


def purge_targets(app, targets):
    """先等待在途写入完成，再物理删除。失败保留墓碑以供重试。"""
    try:
        with app.ingest_write_lock:
            for target in targets:
                purge_document(app, target)
    except Exception as error:
        LOGGER.error("清理依赖异常 error=%s", type(error).__name__)
        raise ApiError(503, "DEPENDENCY_UNAVAILABLE", "清理尚未完成，请重试删除。") from None
