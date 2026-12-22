"""通过受保护的 API 运行现有 TXT Dense 问答链路。"""

from dataclasses import asdict
from typing import Annotated, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field, StringConstraints

from app.pipelines.query.txt_answer import answer_txt
from .auth import Current
from .conversation_citations import CitationLocation
from .conversations import memory_turns, record_turn
from .experiments import Experiment, execute, foreground
from .contracts import ApiError, Identifier, Input, error_responses
from .txt_documents import require_same_access, scope_for

router = APIRouter()


class QueryTxt(Input):
    mode: Literal["fast", "smart"] | None = None
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=3000)]
    kb_ids: list[Identifier] = Field(min_length=1, max_length=20)
    conversation_id: Identifier | None = None


class TxtQueryResult(BaseModel):
    answer: str
    kind: Literal["EVIDENCE", "PARTIAL", "NO_EVIDENCE", "CLARIFY", "CHAT"]
    citations: list[CitationLocation]
    trace_id: str


@router.post("/query/txt", responses={
    **error_responses(403, 404, 409), 200: {"model": TxtQueryResult},
})
def query_documents(payload: QueryTxt, request: Request, identity: Current):
    """固定初始范围，并在外部调用与回答交付前复核。"""
    if len(set(payload.kb_ids)) != len(payload.kb_ids):
        raise ApiError(422, "INVALID_SCOPE", "库标识不得重复。")
    request.state.audit_objects = payload.kb_ids.copy()
    if payload.conversation_id and not payload.mode:
        raise ApiError(422, "INVALID_INPUT", "会话问答需要指定 mode。")
    from app.repositories.txt_search import TxtSearch
    configured=request.app.state.txt_services
    if not payload.mode and configured and isinstance(configured[1],TxtSearch):
        payload=payload.model_copy(update={"mode":"fast"})
    if payload.mode:
        channels = ["dense", "sparse", "bm25"]
        if payload.mode == "smart":
            channels.append("graph")
        options = Experiment(**payload.model_dump(exclude={"conversation_id"}), channels=channels)
        if payload.conversation_id:
            return ask_in_conversation(request, identity, payload, options)
        return response(execute(request, identity, options, False)["answer"], request)
    scope = scope_for(request, identity, tuple(payload.kb_ids))
    services = request.app.state.txt_services
    if services is None:
        raise ApiError(503, "DEPENDENCY_UNAVAILABLE", "问答服务未配置。")
    model, search = services

    def require_access() -> None:
        require_same_access(request, identity, scope)

    try:
        with foreground(request.app.state):
            result = answer_txt(payload.question, scope.document_ids, model, search, require_access=require_access)
    except (RuntimeError, KeyError, ValueError) as error:
        raise ApiError(503, "DEPENDENCY_UNAVAILABLE", "召回或选证暂时不可用。") from error
    require_access()
    return response(result, request)


def ask_in_conversation(request: Request, identity: Current, payload: QueryTxt, options: Experiment):
    """在本人会话内取记忆、执行问答并记录本轮来源。"""
    app = request.app.state
    with app.account_lock:
        user = app.refresh_identity(identity)
    if not app.conversations.find(user.id, payload.conversation_id):
        raise ApiError(404, "NOT_FOUND", "会话不可用。")
    history = memory_turns(app, user, payload.conversation_id, tuple(payload.kb_ids))
    with foreground(app):
        app.active_conversation = payload.conversation_id
        try:
            result = execute(request, identity, options, False, history, locked=True)
        except ApiError as error:
            if error.status >= 500 or error.code == "ACCESS_REVOKED":
                record_turn(request, user, payload.conversation_id, payload.question, payload.kb_ids,
                            history, None, "FAILED")
            raise
        finally:
            app.active_conversation = None
    record_turn(request, user, payload.conversation_id, payload.question, payload.kb_ids, history, result)
    return response(result["answer"], request)


def response(result, request):
    citations = []
    for number, item in enumerate(result.citations, 1):
        locator = asdict(item)
        locator.pop("text")
        citations.append({"n": number, **locator})
    return {"answer": result.answer, "kind": result.kind, "citations": citations,
            "trace_id": request.state.trace_id}
