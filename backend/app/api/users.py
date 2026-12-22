"""系统管理员维护账号和重置口令。"""

from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field, StrictBool, model_validator
from pymongo.errors import DuplicateKeyError

from app.repositories.accounts import Account, Role
from app.security.session_service import PASSWORDS
from .auth import Admin, UserSummary, summary
from .contracts import ApiError, Identifier, Input, NewPassword, error_responses

router = APIRouter(prefix="/users", responses=error_responses(403))


class CreateUser(Input):
    username: Identifier
    password: NewPassword
    role: Role = "user"


class UpdateUser(Input):
    role: Role | None = None
    enabled: StrictBool | None = None
    group_ids: list[Identifier] | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def validate_changes(self):
        changes = self.model_dump(exclude_unset=True)
        if not changes or any(value is None for value in changes.values()):
            raise ValueError("至少提交一个非空变更")
        if self.group_ids is not None and len(set(self.group_ids)) != len(self.group_ids):
            raise ValueError("组 ID 不得重复")
        return self


class ResetPassword(Input):
    new_password: NewPassword


class UserPage(BaseModel):
    items: list[UserSummary]
    total: int


def require_user(request: Request, user_id: str) -> Account:
    """按服务端 ID 查找目标账号。"""
    user = request.app.state.accounts.find(_id=user_id)
    if not user:
        raise ApiError(404, "NOT_FOUND", "资源不可用。")
    return user


@router.get("")
def list_users(
    request: Request, admin: Admin, offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> UserPage:
    users = request.app.state.accounts.users
    items = [summary(Account.model_validate(row))
             for row in users.find().sort("_id", 1).skip(offset).limit(limit)]
    return UserPage(items=items, total=users.count_documents({}))


@router.post("", status_code=201, responses=error_responses(409))
def create_user(payload: CreateUser, request: Request, admin: Admin) -> UserSummary:
    accounts = request.app.state.accounts
    password_hash = PASSWORDS.hash(payload.password)
    try:
        with request.app.state.account_lock:
            request.app.state.require_admin(admin)
            user = accounts.create(payload.username.casefold(), password_hash, payload.role)
    except DuplicateKeyError:
        raise ApiError(409, "INVALID_STATE", "登录名已存在。") from None
    return summary(user)


@router.patch("/{user_id}", responses=error_responses(404, 409))
def update_user(user_id: Identifier, payload: UpdateUser, request: Request, admin: Admin) -> UserSummary:
    accounts = request.app.state.accounts
    changes = payload.model_dump(exclude_unset=True)
    with request.app.state.account_lock:
        request.app.state.require_admin(admin)
        user = require_user(request, user_id)
        loses_admin = changes.get("role", user.role) != "system_admin" or changes.get("enabled") is False
        if user.enabled and user.role == "system_admin" and loses_admin:
            if not accounts.users.find_one({"_id": {"$ne": user.id}, "role": "system_admin", "enabled": True}):
                raise ApiError(409, "INVALID_STATE", "必须保留一个启用的系统管理员。")
        if changes.get("group_ids") and request.app.state.db.rag_demo_groups.count_documents(
            {"_id": {"$in": changes["group_ids"]}}
        ) != len(changes["group_ids"]):
            raise ApiError(422, "INVALID_INPUT", "存在未知用户组。")
        if changes.get("enabled") is False:
            changes["credential_version"] = uuid4().hex
        result = accounts.update(user, changes)
        if result is None:
            raise ApiError(409, "INVALID_STATE", "账号已变更，请重新读取。")
    return summary(result)


@router.put("/{user_id}/password", status_code=204, responses=error_responses(404, 409))
def reset_password(user_id: Identifier, payload: ResetPassword, request: Request, admin: Admin) -> None:
    with request.app.state.account_lock:
        request.app.state.require_admin(admin)
        if not request.app.state.sessions.update_password(require_user(request, user_id), payload.new_password):
            raise ApiError(409, "INVALID_STATE", "账号已变更，请重新读取。")
