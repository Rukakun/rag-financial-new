"""系统管理员查询或整体替换库授权与文档限制。"""

from typing import Annotated

from fastapi import APIRouter, Body, Request

from app.repositories.permissions import DocumentRule, Grant, Permissions
from .auth import Admin
from .contracts import ApiError, Identifier, error_responses

router = APIRouter()


def existing_document(permissions: Permissions, document_id: str, kb_id: str | None) -> dict:
    """使用发布记录确定文档归属，保留旧数据的跨库同名标识。"""
    query = {"document_id": document_id, "status": "READY"}
    if kb_id is not None:
        query["knowledge_base_id"] = kb_id
    rows = list(permissions.publications.find(query, {"_id": 1}).limit(2))
    if not rows:
        raise ApiError(404, "NOT_FOUND", "资源不可用。")
    if len(rows) != 1:
        raise ApiError(409, "INVALID_STATE", "文档标识跨库重复，请指定 kb_id。")
    return rows[0]["_id"]


@router.get("/knowledge-bases/{kb_id}/grants", responses=error_responses(403, 404))
def get_grants(kb_id: Identifier, request: Request, admin: Admin) -> list[Grant]:
    permissions = request.app.state.permissions
    if not permissions.library_exists(kb_id):
        raise ApiError(404, "NOT_FOUND", "资源不可用。")
    return permissions.read_grants(kb_id)


@router.put("/knowledge-bases/{kb_id}/grants", responses=error_responses(403, 404))
def replace_grants(kb_id: Identifier, grants: Annotated[list[Grant], Body(max_length=200)],
                   request: Request, admin: Admin) -> list[Grant]:
    permissions = request.app.state.permissions
    with request.app.state.account_lock:
        request.app.state.require_admin(admin)
        if not permissions.library_exists(kb_id):
            raise ApiError(404, "NOT_FOUND", "资源不可用。")
        if not permissions.subjects_exist(grants):
            raise ApiError(422, "INVALID_INPUT", "存在未知或重复授权主体。")
        permissions.grants.replace_one({"_id": kb_id}, {"_id": kb_id, "items": [
            grant.model_dump() for grant in grants
        ]}, upsert=True)
    return grants


@router.get("/documents/{document_id}/permissions", responses=error_responses(403, 404, 409))
def get_document_rule(document_id: Identifier, request: Request, admin: Admin,
                      kb_id: Identifier | None = None) -> DocumentRule:
    permissions = request.app.state.permissions
    key = existing_document(permissions, document_id, kb_id)
    return permissions.read_rules(key["kb"], (key["doc"],)).get(key["doc"], DocumentRule())


@router.put("/documents/{document_id}/permissions", responses=error_responses(403, 404, 409))
def replace_document_rule(document_id: Identifier, rule: DocumentRule, request: Request,
                          admin: Admin, kb_id: Identifier | None = None) -> DocumentRule:
    permissions = request.app.state.permissions
    with request.app.state.account_lock:
        request.app.state.require_admin(admin)
        key = existing_document(permissions, document_id, kb_id)
        if (rule.mode == "inherit" and rule.subjects) or not permissions.subjects_exist(rule.subjects):
            raise ApiError(422, "INVALID_INPUT", "文档允许名单无效。")
        permissions.rules.replace_one({"_id": key}, {"_id": key, "rule": rule.model_dump()}, upsert=True)
    return rule
