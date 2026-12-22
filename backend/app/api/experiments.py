"""在后端授权范围内执行问答或管理实验。"""

from contextlib import contextmanager, nullcontext
from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field, StringConstraints

from app.adapters.query_model import Meter, MeteredModel
from app.pipelines.query.live_graph import live_graph
from app.pipelines.query.plan import Options, Services, Understanding
from app.pipelines.query.ranking import Passage, Ranked
from app.pipelines.query.recall import AccessInterrupted, AllFailed, RecallList
from app.security.access_scope import ScopeDenied, calculate_scope

from .auth import Current
from .knowledge_bases import can_view_deleting_library
from .contracts import ApiError, Identifier, error_responses

router = APIRouter()


class Experiment(Options):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=3000)]
    kb_ids: list[Identifier] = Field(min_length=1, max_length=20)


class PartEvidence(BaseModel):
    question: str
    candidates: int
    selected: int
    tables: int


class ExperimentResult(BaseModel):
    coverage: list[PartEvidence] = []
    understanding: Understanding
    lists: dict[str, RecallList]
    ranking: list[Ranked]
    context: list[Passage]
    node_ms: dict[str, float]
    rerank_status: str
    trace_id: str


@contextmanager
def foreground(app):
    if not app.query_lock.acquire(blocking=False):
        raise ApiError(409, "RUN_BUSY", "已有问答或实验正在运行。")
    try:
        yield
    finally:
        app.query_lock.release()


def get_scope(app, identity, action, ids):
    with app.account_lock:
        user = app.refresh_identity(identity)
        deleting = {"_id": {"$in": list(ids)}, "deleting": True, "deleted": {"$ne": True}}
        for row in app.permissions.libraries.find(deleting):
            if can_view_deleting_library(app.permissions, user, row["_id"]):
                raise ApiError(409, "INVALID_STATE", "知识库正在删除。")
        try:
            return calculate_scope(app.permissions, user, action, ids)
        except ScopeDenied:
            raise ApiError(404, "NOT_FOUND", "资源不可用。") from None


def bind_services(app, identity, initial):
    def check():
        try:
            current = get_scope(app, identity, initial.action, initial.kb_ids)
            if any(not docs <= current.document_ids[kb] for kb, docs in initial.document_ids.items()):
                raise ApiError(403, "ACCESS_REVOKED", "访问范围已撤销。")
        except Exception as error:
            raise AccessInterrupted from error

    def graph_enabled(kb):
        library = app.permissions.libraries.find_one({"_id": kb}) or {}
        return library.get("graph_enabled", True)

    if not app.txt_services:
        raise ApiError(503, "DEPENDENCY_UNAVAILABLE", "模型或检索服务未配置。")
    model, search = app.txt_services
    return Services(initial, check, search.index, MeteredModel(model, Meter()), graph_enabled)


def execute(request, identity, payload, experiment, history=(), *, locked=False):
    """在授权范围内执行流程；会话问答由调用方传入记忆并持有前台名额。"""
    app = request.app.state
    request.state.audit_objects = payload.kb_ids.copy()
    if len(set(payload.kb_ids)) != len(payload.kb_ids):
        raise ApiError(422, "INVALID_SCOPE", "选库重复。")
    scope = get_scope(app, identity, "manage" if experiment else "read", tuple(payload.kb_ids))
    channels = set(payload.channels)
    if (len(channels) != len(payload.channels) or payload.web != ("web" in channels)
            or (payload.hyde == "on" and "dense" not in channels)):
        raise ApiError(422, "INVALID_CHANNELS", "检索通道与开关冲突。")
    services = bind_services(app, identity, scope)
    if payload.web:
        request.state.audit_objects.append("web")
    with foreground(app) if not locked else nullcontext():
        try:
            result = live_graph.invoke({"question": payload.question, "options": payload, "experiment": experiment,
                                        "services": services, "history": history})
            services.check()
            return result
        except AccessInterrupted as error:
            if isinstance(error.__cause__, ApiError) and error.__cause__.status == 401:
                raise error.__cause__
            if isinstance(error.__cause__, ApiError):
                raise ApiError(403, "ACCESS_REVOKED", "访问范围已撤销。") from error
            raise ApiError(503, "DEPENDENCY_UNAVAILABLE", "权限复核失败。") from error
        except AllFailed as error:
            raise ApiError(503, "ALL_CHANNELS_FAILED", "所有已尝试通道失败。") from error
        except (ValueError, RuntimeError, LookupError, TypeError) as error:
            raise ApiError(503, "DEPENDENCY_UNAVAILABLE", "问答服务暂不可用。") from error


@router.post("/retrieval/experiments", responses={
    **error_responses(403, 404, 409), 200: {"model": ExperimentResult},
})
def run_experiment(payload: Experiment, request: Request, identity: Current):
    """仅返回实验白名单字段，排除服务配置、权限和运行对象。"""
    result = execute(request, identity, payload, True)
    fields = ("understanding", "lists", "ranking", "context", "node_ms", "rerank_status")
    coverage=[]
    selected={hit.key for hit in result["selected"]}
    for i,question in enumerate(result["understanding"].subquestions,1):
        hits={hit.key:hit for name,channel in result["lists"].items()
              if name.endswith(f".part.{i}") for hit in channel.hits}
        keys=selected.intersection(hits)
        tables=sum(1 for k in keys if hits[k].locator and hits[k].locator.chunk_type=="table")
        coverage.append(PartEvidence(question=question,candidates=len(hits),selected=len(keys),tables=tables))
    return {"trace_id": request.state.trace_id,"coverage":coverage, **{key: result[key] for key in fields}}
