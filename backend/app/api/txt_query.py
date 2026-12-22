"""通过受保护的 API 运行现有 TXT Dense 问答链路。"""

from dataclasses import asdict
from typing import Annotated, Literal

from fastapi import APIRouter, Request
from pydantic import Field, StringConstraints

from app.pipelines.query.txt_answer import answer_txt
from .auth import Current
from .experiments import Experiment, execute, foreground
from .contracts import ApiError, Identifier, Input
from .txt_documents import require_same_access, scope_for

router = APIRouter()


class QueryTxt(Input):
    mode: Literal["fast", "smart"] | None = None
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=3000)]
    kb_ids: list[Identifier] = Field(min_length=1, max_length=20)


@router.post("/query/txt")
def query_documents(payload: QueryTxt, request: Request, identity: Current):
    """固定初始范围，并在外部调用与回答交付前复核。"""
    if len(set(payload.kb_ids)) != len(payload.kb_ids):
        raise ApiError(422, "INVALID_SCOPE", "库标识不得重复。")
    request.state.audit_objects = payload.kb_ids.copy()
    if payload.mode:
        channels = ["dense", "sparse", "bm25"]
        if payload.mode == "smart":
            channels.append("graph")
        options = Experiment(**payload.model_dump(), channels=channels)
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


def response(result, request):
    citations = []
    for number, item in enumerate(result.citations, 1):
        locator = asdict(item)
        locator.pop("text")
        citations.append({"n": number, **locator})
    return {"answer": result.answer, "citations": citations, "trace_id": request.state.trace_id}
