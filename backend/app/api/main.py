"""组装本机单进程 FastAPI 服务。"""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Event, Lock, RLock, Thread
from typing import Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from pydantic import BaseModel
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from pymongo.write_concern import WriteConcern

from app.adapters.ingest_model import IngestModel
from app.config import PROJECT_ROOT, load_config
from app.pipelines.ingest.worker import consume
from app.repositories.accounts import Account, Accounts
from app.repositories.conversations import Conversations
from app.repositories.ingest_tasks import IngestTasks
from app.repositories.permissions import Permissions
from app.repositories.txt_index import TxtIndex
from app.repositories.txt_search import TxtSearch
from app.security.session_service import PASSWORDS, Identity, InvalidCredentials, Sessions
from . import experiments
from . import audit, auth, conversations, document_files, groups, ingest_deletions, ingest_tasks, knowledge_bases, permissions, txt_documents, txt_query, users
from . import ask_stream
from .contracts import ApiError, error_responses, install_contracts
from .openapi import install_openapi


class Health(BaseModel):
    """公开健康摘要。"""

    status: Literal["ok", "unavailable"]
    trace_id: str


def create_app(db, *, secret: str, origin: str, bootstrap: tuple[str, str] | None = None,
               close_db=None, txt_services: tuple[IngestModel, TxtSearch] | None = None,
               upload_root: Path | None = None, start_worker: bool = True) -> FastAPI:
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
        stop = Event()
        worker = None
        try:
            initialize_admin(accounts, bootstrap)
            tasks = app.state.ingest_tasks
            tasks.initialize()
            tasks.recover(app.state.permissions.publications)
            app.state.conversations.initialize()
            app.state.conversations.recover()
            if start_worker:
                worker = Thread(target=consume, args=(app.state, stop), daemon=True)
                worker.start()
            yield
        finally:
            if worker:
                stop.set()
                app.state.ingest_wakeup.set()
                worker.join()
            if close_db is not None:
                close_db()

    app = build_http_app(lifespan=lifespan)
    app.state.accounts = accounts
    app.state.sessions = sessions
    app.state.origin = origin
    app.state.db = db
    app.state.permissions = Permissions(db)
    app.state.account_lock = RLock()
    app.state.query_lock = Lock()
    app.state.txt_services = txt_services
    app.state.ingest_tasks = IngestTasks(db)
    app.state.conversations = Conversations(db)
    app.state.active_conversation = None
    app.state.ingest_write_lock = RLock()
    app.state.ingest_wakeup = Event()
    app.state.upload_root = upload_root or PROJECT_ROOT / "runtime/uploads"
    install_identity_checks(app, accounts)
    return app


def build_http_app(*, lifespan=None) -> FastAPI:
    """共用 HTTP 路由装配，离线导出时无需初始化服务依赖。"""
    app = FastAPI(title="金融智能知识库", version="0.2.0", lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)
    install_routes(app)
    install_openapi(app)
    return app


def install_identity_checks(app: FastAPI, accounts: Accounts) -> None:
    """供业务入口在读写及模型调用前复核身份。"""
    def refresh_identity(identity: Identity) -> Account:
        """读取当前账号和单次会话状态。"""
        user = accounts.find(_id=identity.user.id, enabled=True)
        if not user or not accounts.active_session(identity.session_id, user):
            raise InvalidCredentials
        return user

    def require_admin(identity: Identity) -> None:
        """写入前复核正在操作的管理员。"""
        user = refresh_identity(identity)
        if user.role != "system_admin":
            raise ApiError(403, "FORBIDDEN", "需要系统管理员权限。")

    app.state.refresh_identity = refresh_identity
    app.state.require_admin = require_admin


def install_routes(app: FastAPI) -> None:
    """注册身份、授权管理、入库及问答入口。"""
    install_contracts(app)
    audit.install_audit(app)
    for module in (auth, users, groups, permissions, audit, txt_documents, txt_query, experiments, conversations, ask_stream, knowledge_bases, ingest_tasks, document_files, ingest_deletions):
        app.include_router(module.router, prefix="/api/v1", responses=error_responses(500, 503))

    @app.get("/api/v1/health", response_model=Health, responses={
        **error_responses(500),
        503: {"model": Health, "description": "核心依赖不可用。"},
    })
    def health(request: Request, response: Response):
        try:
            request.app.state.db.command("ping")
        except PyMongoError:
            response.status_code = 503
            return {"status": "unavailable", "trace_id": request.state.trace_id}
        return {"status": "ok", "trace_id": request.state.trace_id}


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
    txt_services = None
    if env.get("MILVUS_URL") and env.get("EMBEDDING_MODEL"):
        txt_services = IngestModel(config), TxtSearch(TxtIndex(config))
    return create_app(db, secret=env.get("AUTH_JWT_SECRET") or "",
                      origin=env.get("AUTH_ORIGIN") or "http://127.0.0.1:8000", bootstrap=bootstrap,
                      close_db=client.close, txt_services=txt_services)
