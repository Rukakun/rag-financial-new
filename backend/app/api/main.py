"""组装本机单进程 FastAPI 服务。"""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from threading import RLock
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from pymongo.write_concern import WriteConcern

from app.config import PROJECT_ROOT, load_config
from app.repositories.accounts import Accounts
from app.repositories.permissions import Permissions
from app.security.session_service import PASSWORDS, Identity, InvalidCredentials, Sessions
from . import auth, groups, permissions, users
from .contracts import ApiError, install_contracts


def create_app(db, *, secret: str, origin: str, bootstrap: tuple[str, str] | None = None,
               close_db=None) -> FastAPI:
    """组合配置、依赖与路由，启动时确保至少一位可用管理员。"""
    url = urlsplit(origin)
    if (url.scheme not in {"http", "https"} or not url.hostname or url.path or url.username
            or url.query or url.fragment
            or (url.scheme == "http" and url.hostname not in {"localhost", "127.0.0.1", "::1"})):
        raise ValueError("AUTH_ORIGIN 必须是 HTTPS 源或本机 HTTP 源")
    accounts = Accounts(db)
    sessions = Sessions(accounts, secret)

    @asynccontextmanager
    async def lifespan(app):
        try:
            initialize_admin(accounts, bootstrap)
            yield
        finally:
            if close_db is not None:
                close_db()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.accounts = accounts
    app.state.sessions = sessions
    app.state.origin = origin
    app.state.db = db
    app.state.permissions = Permissions(db)
    app.state.account_lock = RLock()

    def require_admin(identity: Identity) -> None:
        """写入前复核正在操作的管理员。"""
        user = accounts.find(_id=identity.user.id, enabled=True)
        if not user or not accounts.active_session(identity.session_id, user):
            raise InvalidCredentials
        if user.role != "system_admin":
            raise ApiError(403, "FORBIDDEN", "需要系统管理员权限。")

    app.state.require_admin = require_admin
    install_contracts(app)
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(users.router, prefix="/api/v1")
    app.include_router(groups.router, prefix="/api/v1")
    app.include_router(permissions.router, prefix="/api/v1")

    @app.get("/api/v1/health")
    def health(request: Request, response: Response):
        try:
            db.command("ping")
        except PyMongoError:
            response.status_code = 503
            return {"status": "unavailable", "trace_id": request.state.trace_id}
        return {"status": "ok", "trace_id": request.state.trace_id}

    return app


def initialize_admin(accounts: Accounts, bootstrap: tuple[str, str] | None) -> None:
    """首次启动时用本地提供的口令创建管理员。"""
    accounts.initialize()
    if accounts.users.find_one({"role": "system_admin", "enabled": True}):
        return
    if not bootstrap or not 1 <= len(bootstrap[0].strip()) <= 128:
        raise ValueError("首次启动需要 AUTH_BOOTSTRAP_USERNAME 和 AUTH_BOOTSTRAP_PASSWORD")
    if not 12 <= len(bootstrap[1]) <= 128:
        raise ValueError("初始管理员密码必须为 12 至 128 字符")
    accounts.create(bootstrap[0].strip().casefold(), PASSWORDS.hash(bootstrap[1]), "system_admin")


def application() -> FastAPI:
    """为 uvicorn 工厂加载远程 MongoDB 及本地凭据配置。"""
    filename = os.environ.get("RAG_DEMO_ENV_FILE")
    config = load_config(PROJECT_ROOT / "configs/demo.yaml", Path(filename) if filename else None)
    env = config.environment
    client = MongoClient(env["MONGO_URL"], timeoutMS=int(config.timeout_seconds * 1000))
    db = client.get_database(env["MONGO_DB_NAME"], write_concern=WriteConcern(w="majority"))
    bootstrap = (env.get("AUTH_BOOTSTRAP_USERNAME") or "", env.get("AUTH_BOOTSTRAP_PASSWORD") or "")
    return create_app(db, secret=env.get("AUTH_JWT_SECRET") or "",
                      origin=env.get("AUTH_ORIGIN") or "http://127.0.0.1:8000", bootstrap=bootstrap,
                      close_db=client.close)
