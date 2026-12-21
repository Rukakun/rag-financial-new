"""校验密码、签发访问凭据并轮换刷新凭据。"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from uuid import uuid4

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import VerificationError
from pymongo import ReturnDocument

from app.repositories.accounts import Account, Accounts

LIFETIME = timedelta(days=7)
ISSUER = "rag-financial-demo"
PASSWORDS = PasswordHasher(type=Type.ID)


class InvalidCredentials(Exception):
    """登录失败或当前凭据无效。"""


@dataclass(frozen=True)
class Identity:
    """每次请求按数据库现状验证的身份。"""

    user: Account  # 当前账号
    session_id: str  # 当前会话


def verify_password(password_hash: str, password: str) -> bool:
    """密码不匹配及摘要无效统一作为认证失败。"""
    try:
        return PASSWORDS.verify(password_hash, password)
    except VerificationError:
        return False


def digest(token: str) -> str:
    """仅持久化高熵刷新凭据的摘要。"""
    return sha256(token.encode("utf-8")).hexdigest()


class Sessions:
    """访问凭据只标识账号和会话，权限实时查询。"""

    def __init__(self, accounts: Accounts, secret: str):
        if len(secret.encode("utf-8")) < 32:
            raise ValueError("AUTH_JWT_SECRET 至少需要 32 字节")
        self.accounts = accounts
        self.secret = secret
        self.dummy_hash = PASSWORDS.hash(token_urlsafe(32))

    def access_token(self, user: Account, session_id: str) -> str:
        """签发短期访问 JWT。"""
        now = datetime.now(UTC)
        return jwt.encode({
            "iss": ISSUER, "aud": ISSUER, "sub": user.id, "sid": session_id,
            "iat": now, "exp": now + timedelta(minutes=15),
        }, self.secret, algorithm="HS256")

    def login(self, username: str, password: str) -> tuple[Identity, str]:
        """统一拒绝不存在、禁用或口令有误的账号。"""
        user = self.accounts.find(username=username.casefold())
        verified = verify_password(user.password_hash if user else self.dummy_hash, password)
        if not (verified and user and user.enabled):
            raise InvalidCredentials
        refresh = token_urlsafe(32)
        session_id = uuid4().hex
        self.accounts.sessions.insert_one({
            "_id": session_id, "user_id": user.id, "version": user.credential_version,
            "refresh_hash": digest(refresh), "expires_at": datetime.now(UTC) + LIFETIME,
        })
        return Identity(user, session_id), refresh

    def refresh(self, token: str) -> tuple[Identity, str]:
        """用条件更新单次消费旧刷新凭据，再复核账号当前状态。"""
        next_token = token_urlsafe(32)
        row = self.accounts.sessions.find_one_and_update(
            {"refresh_hash": digest(token), "expires_at": {"$gt": datetime.now(UTC)}},
            {"$set": {"refresh_hash": digest(next_token)}}, return_document=ReturnDocument.AFTER,
        )
        if not row:
            raise InvalidCredentials
        user = self.accounts.find(_id=row["user_id"], enabled=True, credential_version=row["version"])
        if not user:
            raise InvalidCredentials
        return Identity(user, row["_id"]), next_token

    def authenticate(self, token: str) -> Identity:
        """固定算法、签发者和受众，再检查服务端会话。"""
        try:
            claims = jwt.decode(
                token, self.secret, algorithms=["HS256"], issuer=ISSUER, audience=ISSUER,
                options={"require": ["iss", "aud", "sub", "sid", "iat", "exp"]},
            )
        except jwt.InvalidTokenError:
            raise InvalidCredentials from None
        if not isinstance(claims["sid"], str):
            raise InvalidCredentials
        user = self.accounts.find(_id=claims["sub"], enabled=True)
        if not user or not self.accounts.active_session(claims["sid"], user):
            raise InvalidCredentials
        return Identity(user, claims["sid"])

    def update_password(self, user: Account, new_password: str) -> bool:
        """用新摘要及凭据版本原子失效旧登录。"""
        return self.accounts.update(user, {
            "password_hash": PASSWORDS.hash(new_password), "credential_version": uuid4().hex,
        }) is not None

    def logout(self, identity: Identity) -> None:
        """只撤销验证通过的当前会话。"""
        self.accounts.sessions.delete_one({"_id": identity.session_id, "user_id": identity.user.id})
