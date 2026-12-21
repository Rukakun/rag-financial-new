"""保存账户和登录会话。"""

from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel
from pymongo import ReturnDocument

Role = Literal["user", "knowledge_admin", "system_admin"]


class Account(BaseModel):
    """当前账号资料及凭据版本。"""

    id: str  # 用户 ID
    username: str  # 登录名
    role: Role  # 当前角色
    enabled: bool  # 当前状态
    group_ids: list[str]  # 当前所属组
    password_hash: str  # Argon2id 摘要
    credential_version: str  # 改密及禁用后立即废弃旧会话


class Accounts:
    """用单个账号文档更新凭据版本。"""

    def __init__(self, db):
        self.users = db.rag_demo_users
        self.sessions = db.rag_demo_sessions

    def initialize(self) -> None:
        """在启动时建立用户名唯一约束和过期会话索引。"""
        self.users.create_index("username", unique=True)
        self.sessions.create_index("expires_at", expireAfterSeconds=0)

    def create(self, username: str, password_hash: str, role: Role) -> Account:
        """新增一名启用的用户。"""
        user = Account(id=uuid4().hex, username=username, role=role, enabled=True,
                       group_ids=[], password_hash=password_hash, credential_version=uuid4().hex)
        self.users.insert_one({"_id": user.id, **user.model_dump()})
        return user

    def find(self, **query) -> Account | None:
        """按唯一键查询账号并读出最新角色及状态。"""
        row = self.users.find_one(query)
        return Account.model_validate(row) if row else None

    def update(self, user: Account, changes: dict) -> Account | None:
        """通过凭据版本和当前角色进行条件更新。"""
        row = self.users.find_one_and_update(
            {"_id": user.id, "credential_version": user.credential_version, "role": user.role,
             "enabled": user.enabled, "group_ids": user.group_ids},
            {"$set": changes}, return_document=ReturnDocument.AFTER,
        )
        return Account.model_validate(row) if row else None

    def active_session(self, session_id: str, user: Account) -> bool:
        """过期清理延迟时，仍在查询中排除失效会话。"""
        return self.sessions.find_one({
            "_id": session_id, "user_id": user.id, "version": user.credential_version,
            "expires_at": {"$gt": datetime.now(UTC)},
        }, {"_id": 1}) is not None
