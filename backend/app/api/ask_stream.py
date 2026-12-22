"""会话流式问答：按 SSE 事件输出进度、引用、正文、用量与终态。"""

import asyncio
import logging
import re
from dataclasses import replace
from queue import Empty, Queue
from threading import Event, Thread
from time import perf_counter
from typing import Annotated, Literal

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import Field, StringConstraints
from starlette.concurrency import run_in_threadpool

from app.adapters.query_model import MeteredModel
from app.pipelines.query.events import EventStream
from app.pipelines.query.live_graph import live_graph
from app.pipelines.query.live_state import LiveState
from app.pipelines.query.recall import AccessInterrupted, AllFailed, Cancelled
from app.security.conversation_access import review

from .auth import Current
from .conversations import memory_turns, turn_fields
from .contracts import ApiError, Identifier, Input, error_responses, string_header
from .experiments import Experiment, bind_services, get_scope

router = APIRouter()
LOGGER = logging.getLogger(__name__)
STAGES = {"understand": "正在理解问题", "enhance": "正在扩展查询", "retrieve": "正在检索",
          "rank": "正在排序证据", "answer": "正在整理回答"}
CITED = re.compile(r"\[(\d+)\]")
POLL_SECONDS = 0.05


class AskInput(Input):
    """流式提问，显式选库替换本轮范围。"""

    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=3000)]
    kb_ids: list[Identifier] | None = Field(default=None, min_length=1, max_length=20)
    mode: Literal["fast", "smart"] = "smart"
    web: bool = False


class AskResponse(StreamingResponse):
    """连接关闭时即唤醒工作线程，即使生成器停在 yield。"""

    def __init__(self, body, token: Event):
        super().__init__(body, media_type="text/event-stream",
                         headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
        self.token = token

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.token.set()


def options_for(payload: AskInput, kb_ids: list[str]) -> Experiment:
    """按模式与联网开关建立本轮通道。"""
    channels = ["dense", "sparse", "bm25"]
    if payload.mode == "smart":
        channels.append("graph")
    if payload.web:
        channels.append("web")
    return Experiment(question=payload.question, kb_ids=kb_ids, mode=payload.mode, web=payload.web,
                      channels=channels)


def prepare(request: Request, identity, conversation_id: str, payload: AskInput):
    """预检身份、会话与范围，占用前台名额并登记生成中的轮次。"""
    app = request.app.state
    with app.account_lock:
        user = app.refresh_identity(identity)
        conversation = app.conversations.find(user.id, conversation_id)
        if not conversation:
            raise ApiError(404, "NOT_FOUND", "会话不可用。")
        kb_ids = list(payload.kb_ids or conversation.kb_ids)
        if len(set(kb_ids)) != len(kb_ids):
            raise ApiError(422, "INVALID_SCOPE", "库标识不得重复。")
        request.state.audit_objects = kb_ids.copy()
        scope = get_scope(app, identity, "read", tuple(kb_ids))
        history = memory_turns(app, user, conversation_id, tuple(kb_ids))
        if not app.query_lock.acquire(blocking=False):
            raise ApiError(409, "RUN_BUSY", "已有问答或实验正在运行。")
        try:
            turn = app.conversations.add_turn(user.id, conversation_id, {
                "question": payload.question, "kb_ids": kb_ids, "status": "STREAMING",
                "answer": "", "sources": [], "cited": [],
                "memory_turn_ids": [item.id for item in history],
                "trace_id": request.state.trace_id})
        except Exception:
            app.query_lock.release()
            raise
        app.active_conversation = conversation_id
    return user, turn, history, options_for(payload, kb_ids), scope


def execute_stream(app, identity, options, history, token, emit, scope):
    """按节点推送进度并返回最终状态与用量，取消与权限异常向上抛出。"""
    if token.is_set():
        raise Cancelled
    services = bind_services(app, identity, scope or get_scope(app, identity, "read", tuple(options.kb_ids)))
    base = services.check

    def check():
        if token.is_set():
            raise Cancelled
        with app.account_lock:
            base()
            if history:
                user = app.refresh_identity(identity)
                access = review(app.permissions, user, list(history))
                if access.hidden or any(access.removed.values()):
                    raise AccessInterrupted from ApiError(403, "ACCESS_REVOKED", "记忆来源已失效。")

    metered = MeteredModel(services.model.model, services.model.meter, check)
    guarded = replace(services, check=check, model=metered)
    state: LiveState = {"question": options.question, "options": options, "experiment": False,
                        "services": guarded, "history": history}
    for update in live_graph.stream(state, stream_mode="updates"):
        for name, values in update.items():
            state.update(values)
            emit(name, stage_message(name, state), check)
    guarded.check()
    return state, guarded.model.meter


def stage_message(stage: str, state: LiveState) -> str:
    """进度中公开降级类别，不返回外部服务异常内容。"""
    degraded = (
        (stage == "understand" and state["understanding"].degraded)
        or (stage == "enhance" and state["understanding"].hyde_status == "failed")
        or (stage == "retrieve" and any(item.status == "failed" for item in state["lists"].values()))
        or (stage == "rank" and state["rerank_status"] == "failed")
    )
    return STAGES[stage] + ("（部分能力降级）" if degraded else "")


def failure(error: Exception) -> tuple[str, str]:
    """把执行异常映射为流内错误码与提示。"""
    if isinstance(error, AccessInterrupted):
        cause = error.__cause__
        if isinstance(cause, ApiError) and cause.status == 401:
            return "UNAUTHENTICATED", "登录信息无效或会话已失效。"
        if isinstance(cause, ApiError):
            return "ACCESS_REVOKED", "访问范围已撤销。"
        return "DEPENDENCY_UNAVAILABLE", "权限复核失败。"
    if isinstance(error, AllFailed):
        return "ALL_CHANNELS_FAILED", "所有已尝试通道失败。"
    if isinstance(error, ApiError):
        return error.code, error.message
    LOGGER.error("stage=ask_stream error=%s", type(error).__name__)
    return "DEPENDENCY_UNAVAILABLE", "问答服务暂不可用。"


def run_turn(app, identity, user, turn, options, history, token, queue, *, scope=None) -> None:
    """执行问答并持有前台名额，直到发送端保存终态或断连。"""
    def emit(stage: str, message: str, check) -> None:
        queue.put(("status", (stage, message, check)))

    try:
        state, meter = execute_stream(app, identity, options, history, token, emit, scope)
        queue.put(("result", (state, meter)))
        token.wait()
    except Cancelled:
        finish(app, user.id, turn, "STOPPED")
        queue.put(("stopped", None))
    except Exception as error:
        finish(app, user.id, turn, "FAILED")
        queue.put(("error", failure(error)))
    finally:
        if token.is_set():
            finish(app, user.id, turn, "STOPPED")
        app.active_conversation = None
        app.query_lock.release()


def finish(app, user_id, turn, status, state=None):
    """状态只能从生成中转移一次，存储异常交给调用方报告。"""
    try:
        return app.conversations.finish_turn(user_id, turn.id, turn_fields(state, status, turn.trace_id))
    except Exception as error:
        LOGGER.error("stage=finish_turn trace_id=%s error=%s", turn.trace_id, type(error).__name__)
        return False


def body_frames(events: EventStream, answer):
    """先发首次引用的 citation，再按段落发送正文增量。"""
    seen = set()
    for index, paragraph in enumerate(answer.answer.split("\n\n")):
        prefix = "" if index == 0 else "\n\n"
        for number in map(int, CITED.findall(paragraph)):
            if number not in seen and 1 <= number <= len(answer.citations):
                seen.add(number)
                yield events.citation, (number, answer.citations[number - 1])
        if paragraph:
            yield events.content, (prefix + paragraph,)


async def result_frames(app, user_id, turn, events, state, meter, start):
    """逐帧复核权限，正文发送后再提交完成终态。"""
    check = state["services"].check
    ttft = None
    for encode, args in body_frames(events, state["answer"]):
        await run_in_threadpool(check)
        frame = encode(*args)
        if ttft is None and frame.startswith("event: content"):
            ttft = round((perf_counter() - start) * 1000, 2)
        yield frame
    await run_in_threadpool(check)
    yield events.usage(meter, round((perf_counter() - start) * 1000, 2), ttft)

    def complete():
        with app.account_lock:
            check()
            if not finish(app, user_id, turn, "COMPLETED", state):
                raise ApiError(503, "DEPENDENCY_UNAVAILABLE", "轮次保存失败。")

    await run_in_threadpool(complete)


async def frames(app, user, turn, queue: Queue, token: Event, worker: Thread):
    """按队列产出事件帧，连接关闭时通知工作线程停止。"""
    events = EventStream(turn.trace_id, turn.id)
    start = perf_counter()
    try:
        yield events.status("understand", STAGES["understand"])
        while True:
            try:
                kind, value = queue.get_nowait()
            except Empty:
                await asyncio.sleep(POLL_SECONDS)
                continue
            if kind == "status":
                stage, message, check = value
                await run_in_threadpool(check)
                yield events.status(stage, message)
                continue
            if kind == "result":
                async for frame in result_frames(app, user.id, turn, events, *value, start):
                    yield frame
                token.set()
                await run_in_threadpool(worker.join)
                yield events.done("COMPLETED")
            elif kind == "error":
                yield events.error(*value)
                yield events.done("FAILED")
            else:
                yield events.done("STOPPED")
            return
    except Cancelled:
        yield events.done("STOPPED")
    except Exception as error:
        await run_in_threadpool(finish, app, user.id, turn, "FAILED")
        yield events.error(*failure(error))
        yield events.done("FAILED")
    finally:
        token.set()


@router.post("/conversations/{conversation_id}/stream", response_class=StreamingResponse, responses={
    **error_responses(404, 409),
    200: {
        "description": "SP-09 SSE。连接建立后以 error 帧报告流内错误，以 done 帧报告终态。",
        "content": {"text/event-stream": {"schema": {"type": "string"}}},
        "headers": {"Cache-Control": string_header("no-store"), "X-Accel-Buffering": string_header("no")},
    },
})
async def ask_stream(conversation_id: Identifier, payload: AskInput, request: Request, identity: Current):
    """预检通过后以 text/event-stream 返回本轮事件。"""
    user, turn, history, options, scope = await run_in_threadpool(
        prepare, request, identity, conversation_id, payload)
    app = request.app.state
    queue, token = Queue(), Event()
    worker = Thread(target=run_turn, args=(app, identity, user, turn, options, history, token, queue),
                    kwargs={"scope": scope}, daemon=True)
    try:
        worker.start()
    except Exception:
        await run_in_threadpool(finish, app, user.id, turn, "FAILED")
        app.active_conversation = None
        app.query_lock.release()
        raise
    return AskResponse(frames(app, user, turn, queue, token, worker), token)
