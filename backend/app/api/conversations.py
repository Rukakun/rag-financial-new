"""本人会话与轮次的创建、列表、读取和删除。"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field

from app.pipelines.query.memory import select_memory
from app.repositories.accounts import Account
from app.repositories.conversations import DEFAULT_TITLE, Conversation, Source, Turn, source_key
from app.security.conversation_access import Reviewed, review
from .auth import Current
from .contracts import ApiError, Identifier, Input, error_responses
from .txt_documents import scope_for

router = APIRouter(prefix="/conversations")


class ConversationInput(Input):
    kb_ids: list[Identifier] = Field(min_length=1, max_length=20)


class ConversationView(BaseModel):
    id: str
    title: str
    kb_ids: list[str]
    created_at: datetime
    updated_at: datetime


class ConversationPage(BaseModel):
    items: list[ConversationView]
    total: int


class CitationLocation(BaseModel):
    n: int
    knowledge_base_id: str
    document_id: str
    chunk_id: str
    filename: str
    paragraph: int
    start_line: int
    end_line: int
    page: int | None = None
    section: str | None = None
    asset_id: str | None = None


class Citation(CitationLocation):
    available: bool = True


class TurnView(BaseModel):
    id: str
    question: str
    answer: str
    status: str
    kind: str | None = None
    kb_ids: list[str]
    citations: list[Citation]
    trace_id: str
    created_at: datetime


class TurnPage(BaseModel):
    items: list[TurnView]
    total: int


def memory_turns(app, user: Account, conversation_id: str, kb_ids: tuple[str, ...]) -> tuple[Turn, ...]:
    """取本人会话中可用于指代补全的最近三轮。"""
    turns = app.conversations.turns_of(user.id, conversation_id)
    return select_memory(turns, kb_ids, review(app.permissions, user, turns))


def turn_fields(result: dict | None, status: str, trace_id: str) -> dict:
    """按执行结果生成回答、状态、类型、实际送入模型的来源与引用。"""
    answer = result["answer"] if result else None
    evidence = [hit.locator for hit in result.get("selected", ()) if hit.locator] if result else []
    sources = [Source(**{key: getattr(item, key) for key in Source.model_fields}) for item in evidence]
    return {"answer": answer.answer if answer else "", "status": status,
            "kind": answer.kind if answer else None,
            "sources": [source.model_dump() for source in sources],
            "cited": [source_key(item) for item in answer.citations] if answer else [],
            "trace_id": trace_id}


def record_turn(request: Request, user: Account, conversation_id: str, question: str, kb_ids: list[str],
                history: tuple[Turn, ...], result: dict | None, status: str = "COMPLETED") -> None:
    """保存一轮问答、实际送入模型的本地来源和记忆依赖。"""
    request.app.state.conversations.add_turn(user.id, conversation_id, {
        "question": question, "kb_ids": list(kb_ids),
        "memory_turn_ids": [turn.id for turn in history],
        **turn_fields(result, status, request.state.trace_id),
    })


def _owned(app, user: Account, conversation_id: str) -> Conversation:
    """非本人会话统一视为不可用。"""
    conversation = app.conversations.find(user.id, conversation_id)
    if not conversation:
        raise ApiError(404, "NOT_FOUND", "资源不可用。")
    return conversation


def _visible_title(app, user: Account, conversation: Conversation) -> str:
    """标题来源轮次失权时回退为默认标题。"""
    if not conversation.title_turn_id:
        return conversation.title
    turns = app.conversations.turns_by_ids(user.id, [conversation.title_turn_id])
    if not turns:
        return conversation.title
    dependencies = app.conversations.turns_by_ids(user.id, turns[0].memory_turn_ids)
    if conversation.title_turn_id in review(app.permissions, user, turns + dependencies).hidden:
        return DEFAULT_TITLE
    return conversation.title


def _conversation_view(conversation: Conversation, title: str) -> ConversationView:
    return ConversationView(id=conversation.id, title=title, kb_ids=conversation.kb_ids,
                            created_at=conversation.created_at, updated_at=conversation.updated_at)


def _turn_view(turn: Turn, reviewed: Reviewed) -> TurnView:
    """按引用编号还原出处，并标记已删除的来源。"""
    removed = reviewed.removed.get(turn.id, frozenset())
    by_key = {source_key(item): item for item in turn.sources}
    citations = []
    for number, key in enumerate(turn.cited, 1):
        source = by_key.get(key)
        if source is not None:
            citations.append(Citation(
                n=number, available=(source.knowledge_base_id, source.document_id) not in removed,
                **source.model_dump()))
    return TurnView(id=turn.id, question=turn.question, answer=turn.answer, status=turn.status,
                    kind=turn.kind, kb_ids=turn.kb_ids, citations=citations, trace_id=turn.trace_id,
                    created_at=turn.created_at)


@router.post("", status_code=201, responses=error_responses(404))
def create_conversation(payload: ConversationInput, request: Request, identity: Current) -> ConversationView:
    """要求全部选库可读，新会话不继承任何上下文。"""
    app = request.app.state
    if len(set(payload.kb_ids)) != len(payload.kb_ids):
        raise ApiError(422, "INVALID_SCOPE", "库标识不得重复。")
    request.state.audit_objects = payload.kb_ids.copy()
    with app.account_lock:
        user = app.refresh_identity(identity)
        scope_for(request, identity, tuple(payload.kb_ids))
        conversation = app.conversations.create(user.id, list(payload.kb_ids))
    return _conversation_view(conversation, conversation.title)


@router.get("")
def list_conversations(request: Request, identity: Current, offset: Annotated[int, Query(ge=0)] = 0,
                       limit: Annotated[int, Query(ge=1, le=100)] = 30) -> ConversationPage:
    """按最近更新时间倒序返回本人会话。"""
    app = request.app.state
    with app.account_lock:
        user = app.refresh_identity(identity)
        rows, total = app.conversations.page(user.id, offset, limit)
        items = [_conversation_view(row, _visible_title(app, user, row)) for row in rows]
    return ConversationPage(items=items, total=total)


@router.get("/{conversation_id}/turns", responses=error_responses(404))
def list_turns(conversation_id: Identifier, request: Request, identity: Current,
               offset: Annotated[int, Query(ge=0)] = 0,
               limit: Annotated[int, Query(ge=1, le=100)] = 30) -> TurnPage:
    """先按当前权限隐藏失权轮次，再分页返回。"""
    app = request.app.state
    with app.account_lock:
        user = app.refresh_identity(identity)
        _owned(app, user, conversation_id)
        turns = app.conversations.turns_of(user.id, conversation_id)
        reviewed = review(app.permissions, user, turns)
    visible = [turn for turn in turns if turn.id not in reviewed.hidden]
    return TurnPage(items=[_turn_view(turn, reviewed) for turn in visible[offset:offset + limit]],
                    total=len(visible))


@router.delete("/{conversation_id}", status_code=204, responses=error_responses(404, 409))
def delete_conversation(conversation_id: Identifier, request: Request, identity: Current) -> None:
    """仅清理本人会话及轮次，存在活动生成时先停止。"""
    app = request.app.state
    with app.account_lock:
        user = app.refresh_identity(identity)
        _owned(app, user, conversation_id)
        if app.active_conversation == conversation_id:
            raise ApiError(409, "INVALID_STATE", "会话正在生成回答。")
        app.conversations.delete(user.id, conversation_id)
