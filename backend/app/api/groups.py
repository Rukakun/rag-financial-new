"""系统管理员创建、更新和删除用户组。"""

from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel
from pymongo import ReturnDocument

from .auth import Admin
from .contracts import ApiError, Identifier, Input, error_responses

router = APIRouter(prefix="/groups", responses=error_responses(403))


class GroupInput(Input):
    name: Identifier


class Group(BaseModel):
    id: str
    name: str


class GroupPage(BaseModel):
    items: list[Group]
    total: int


@router.get("")
def list_groups(request: Request, admin: Admin, offset: Annotated[int, Query(ge=0)] = 0,
                limit: Annotated[int, Query(ge=1, le=100)] = 30) -> GroupPage:
    groups = request.app.state.permissions.groups
    rows = groups.find().sort("_id", 1).skip(offset).limit(limit)
    return GroupPage(items=[Group(id=row["_id"], name=row["name"]) for row in rows],
                     total=groups.count_documents({}))


@router.post("", status_code=201)
def create_group(payload: GroupInput, request: Request, admin: Admin) -> Group:
    with request.app.state.account_lock:
        request.app.state.require_admin(admin)
        row = {"_id": uuid4().hex, "name": payload.name}
        request.app.state.permissions.groups.insert_one(row)
    return Group(id=row["_id"], name=row["name"])


@router.patch("/{group_id}", responses=error_responses(404))
def rename_group(group_id: Identifier, payload: GroupInput, request: Request, admin: Admin) -> Group:
    with request.app.state.account_lock:
        request.app.state.require_admin(admin)
        row = request.app.state.permissions.groups.find_one_and_update(
            {"_id": group_id}, {"$set": {"name": payload.name}}, return_document=ReturnDocument.AFTER,
        )
    if not row:
        raise ApiError(404, "NOT_FOUND", "资源不可用。")
    return Group(id=row["_id"], name=row["name"])


@router.delete("/{group_id}", status_code=204, responses=error_responses(404))
def delete_group(group_id: Identifier, request: Request, admin: Admin) -> None:
    with request.app.state.account_lock:
        request.app.state.require_admin(admin)
        permissions = request.app.state.permissions
        if permissions.groups.delete_one({"_id": group_id}).deleted_count != 1:
            raise ApiError(404, "NOT_FOUND", "资源不可用。")
        permissions.users.update_many({"group_ids": group_id}, {"$pull": {"group_ids": group_id}})
        target = {"subject_id": group_id, "subject_type": "group"}
        permissions.grants.update_many({"items": {"$elemMatch": target}}, {"$pull": {"items": target}})
        permissions.rules.update_many({"rule.subjects": {"$elemMatch": target}}, {"$pull": {"rule.subjects": target}})
