"""验证会话流式问答的事件次序、终态持久化、停止与在途撤权。"""

import asyncio
import json
import sys
from datetime import UTC, datetime
from queue import Queue
from threading import Event
from time import monotonic, sleep

import pytest
from pymongo.errors import PyMongoError

from app.adapters.model_process import run_model_process
from app.api import ask_stream, audit
from app.pipelines.query import recall
from app.repositories.query_sources import Hit


def _frames(text: str) -> list[dict]:
    """按空行切分帧并还原 data 载荷。"""
    return [json.loads(block.split("data: ", 1)[1]) for block in text.strip().split("\n\n")]


def _conversation(client, headers) -> str:
    return client.post("/api/v1/conversations", headers=headers, json={"kb_ids": ["bank"]}).json()["id"]


def test_stream_orders_events_and_persists_turn(conversation_app):
    client, _, _, _, staff = conversation_app
    cid = _conversation(client, staff)
    response = client.post(f"/api/v1/conversations/{cid}/stream", headers=staff,
                           json={"question": "2024年净利润？", "mode": "fast"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    frames = _frames(response.text)
    assert [item["seq"] for item in frames] == list(range(1, len(frames) + 1))
    assert len({item["trace_id"] for item in frames}) == 1
    assert len({item["turn_id"] for item in frames}) == 1
    events = [item["event"] for item in frames]
    assert events[0] == "status" and events[-1] == "done" and events.count("usage") == 1
    assert frames[-1]["data"]["status"] == "COMPLETED"
    citation = next(item for item in frames if item["event"] == "citation")
    content = [item for item in frames if item["event"] == "content"]
    assert frames.index(citation) < frames.index(content[0])
    assert citation["data"]["locator"]["document_id"] == "visible"
    assert citation["data"]["locator"]["knowledge_base_id"] == "bank"
    assert "".join(item["data"]["delta"] for item in content) == "2024年净利润 visible [1]"
    turns = client.get(f"/api/v1/conversations/{cid}/turns", headers=staff).json()
    assert turns["total"] == 1 and turns["items"][0]["status"] == "COMPLETED"
    assert turns["items"][0]["kind"] == "EVIDENCE"
    saved = turns["items"][0]["citations"][0]
    assert citation["data"]["locator"]["chunk_id"] == saved["chunk_id"]
    chunk_path = f"/api/v1/documents/visible/chunks?kb_id=bank&chunk_id={saved['chunk_id']}"
    chunk = client.get(chunk_path, headers=staff).json()
    assert chunk["total"] == 1 and chunk["items"][0]["chunk_id"] == saved["chunk_id"]
    assert client.get(chunk_path.replace("/visible/", "/restricted/"), headers=staff).status_code == 404


def test_web_citation_is_emitted_and_restored_only_after_enabled_search(conversation_app, monkeypatch):
    client, model, db, _, staff = conversation_app
    cid = _conversation(client, staff)
    url = "https://example.org/report"
    searches = []

    def search(_config, question, **_):
        searches.append(question)
        return [Hit(url, "2024年公开公告", 1, url=url, title="公告")]

    monkeypatch.setattr(recall, "web_hits", search)
    original = model.request

    def select_both(endpoint, name, payload):
        data = json.loads(payload["messages"][1]["content"])
        if "sources" in data:
            matches = [{"source": item["source"], "first": 1, "last": 1} for item in data["sources"]]
            return {"choices": [{"message": {"content": json.dumps({"matches": matches})}}]}
        return original(endpoint, name, payload)

    monkeypatch.setattr(model, "request", select_both)
    before = db.rag_demo_txt_publications.count_documents({})
    path = f"/api/v1/conversations/{cid}"
    for enabled in (False, True):
        response = client.post(path + "/stream", headers=staff,
                               json={"question": "2024年公告？", "mode": "fast", "web": enabled})
        frames = _frames(response.raise_for_status().text)
        citations = [event["data"] for event in frames if event["event"] == "citation"]
        expected = {"text", "web"} if enabled else {"text"}
        assert {item["kind"] for item in citations} == expected
        assert len(searches) == int(enabled)
    actual = next(item for item in citations if item["kind"] == "web")
    assert actual["locator"] is None and actual["url"] == url
    saved = client.get(path + "/turns", headers=staff).raise_for_status().json()["items"][0]["citations"]
    assert next(item for item in saved if item.get("kind") == "web") == actual
    assert db.rag_demo_txt_publications.count_documents({}) == before


def test_revocation_during_stream_reports_error(conversation_app):
    client, model, db, admin, staff = conversation_app
    cid = _conversation(client, staff)
    original = model.request

    def revoke(endpoint, name, payload):
        client.put("/api/v1/knowledge-bases/bank/grants", headers=admin, json=[]).raise_for_status()
        return original(endpoint, name, payload)

    model.request = revoke
    response = client.post(f"/api/v1/conversations/{cid}/stream", headers=staff,
                           json={"question": "2024年净利润？", "mode": "fast"})
    frames = _frames(response.text)
    assert [item["event"] for item in frames][-2:] == ["error", "done"]
    assert frames[-2]["data"]["code"] == "ACCESS_REVOKED"
    assert frames[-1]["data"]["status"] == "FAILED"
    assert not [item for item in frames if item["event"] in {"citation", "content"}]
    assert db.rag_demo_turns.find_one({"conversation_id": cid})["status"] == "FAILED"


def test_cancel_saves_stopped_turn_and_releases_slot(conversation_app):
    client, _, _, _, staff = conversation_app
    cid = _conversation(client, staff)
    app = client.app.state
    identity = app.sessions.authenticate(staff["Authorization"].split(" ", 1)[1])
    user = app.refresh_identity(identity)
    turn = app.conversations.add_turn(user.id, cid, {
        "question": "2024年净利润？", "kb_ids": ["bank"], "status": "STREAMING", "answer": "",
        "sources": [], "cited": [], "memory_turn_ids": [], "trace_id": "tr"})
    options = ask_stream.options_for(ask_stream.AskInput(question="2024年净利润？", mode="fast"), ["bank"])
    cancel, queue = Event(), Queue()
    cancel.set()
    app.query_lock.acquire()
    app.active_conversation = cid
    ask_stream.run_turn(app, identity, user, turn, options, (), cancel, queue)
    assert queue.get_nowait()[0] == "stopped"
    assert app.conversations.turns_of(user.id, cid)[0].status == "STOPPED"
    assert not app.query_lock.locked() and app.active_conversation is None


def test_restart_marks_streaming_turn_stopped(conversation_app):
    client, _, db, _, staff = conversation_app
    cid = _conversation(client, staff)
    user_id = client.get("/api/v1/auth/me", headers=staff).json()["id"]
    db.rag_demo_turns.insert_one({
        "_id": "t1", "conversation_id": cid, "user_id": user_id, "question": "q", "answer": "",
        "status": "STREAMING", "kb_ids": ["bank"], "sources": [], "cited": [], "memory_turn_ids": [],
        "trace_id": "tr", "created_at": datetime.now(UTC)})
    client.app.state.conversations.recover()
    assert db.rag_demo_turns.find_one({"_id": "t1"})["status"] == "STOPPED"


def test_preflight_rejects_foreign_busy_and_invalid_scope(conversation_app):
    client, _, _, admin, staff = conversation_app
    cid = _conversation(client, staff)
    path = f"/api/v1/conversations/{cid}/stream"
    assert client.post(path, headers=admin, json={"question": "2024年净利润？"}).status_code == 404
    assert client.post(path, headers=staff, json={"question": "q", "kb_ids": []}).status_code == 422
    assert client.post(path, headers=staff, json={"question": "q", "kb_ids": ["missing"]}).status_code == 404
    client.app.state.query_lock.acquire()
    try:
        assert client.post(path, headers=staff, json={"question": "2024年净利润？"}).status_code == 409
    finally:
        client.app.state.query_lock.release()


def _exchange(client, cid, headers, on_body):
    """运行真实 ASGI 流并在发送边界注入断连或权限变更。"""
    async def request():
        disconnected = asyncio.Event()
        first_request = True

        async def receive():
            nonlocal first_request
            if first_request:
                first_request = False
                return {"type": "http.request", "body": b'{"question":"2024?", "mode":"fast"}'}
            await disconnected.wait()
            return {"type": "http.disconnect"}

        async def send(message):
            if message["type"] == "http.response.body" and message.get("body"):
                await on_body(message["body"].decode(), disconnected)

        path = f"/api/v1/conversations/{cid}/stream"
        headers_bytes = [(key.lower().encode(), value.encode()) for key, value in headers.items()]
        await asyncio.wait_for(client.app({
            "type": "http", "asgi": {"spec_version": "2.3"}, "method": "POST", "scheme": "https",
            "path": path, "root_path": "", "query_string": b"",
            "headers": [*headers_bytes, (b"content-type", b"application/json")],
        }, receive, send), timeout=5)

    asyncio.run(request())


def test_http_disconnect_releases_foreground(conversation_app):
    client, _, db, _, staff = conversation_app
    cid = _conversation(client, staff)

    async def disconnect(frame, disconnected):
        disconnected.set()

    _exchange(client, cid, staff, disconnect)
    lock = client.app.state.query_lock
    deadline = monotonic() + 2
    while lock.locked() and monotonic() < deadline:
        sleep(0.01)
    assert not lock.locked()
    assert db.rag_demo_turns.find_one({"conversation_id": cid})["status"] == "STOPPED"


def test_revocation_after_citation_prevents_following_content(conversation_app):
    client, _, db, admin, staff = conversation_app
    cid = _conversation(client, staff)
    events = []

    async def revoke(frame, disconnected):
        event = _frames(frame)[0]
        events.append(event)
        if event["event"] == "citation":
            response = await asyncio.to_thread(
                client.put, "/api/v1/knowledge-bases/bank/grants", headers=admin, json=[])
            response.raise_for_status()

    _exchange(client, cid, staff, revoke)
    assert [item["seq"] for item in events] == list(range(1, len(events) + 1))
    assert [item["event"] for item in events][-3:] == ["citation", "error", "done"]
    assert events[-2]["data"]["code"] == "ACCESS_REVOKED"
    assert db.rag_demo_turns.find_one({"conversation_id": cid})["status"] == "FAILED"


@pytest.mark.parametrize("all_failed", [False, True])
def test_stream_reports_retrieval_degradation(conversation_app, monkeypatch, all_failed):
    client, _, db, _, staff = conversation_app
    cid = _conversation(client, staff)
    db.rag_demo_txt_publications.update_many({}, {"$set": {"index_kind": "bge_m3"}})
    monkeypatch.setattr(recall, "encode", lambda services, kind, texts: [("m", (1.0,), ())] * len(texts))
    original = recall.vector_hits

    def search(services, rows, channel, encoded, limit):
        if channel == "dense" and not all_failed:
            return original(services, rows, channel, encoded, limit)
        raise RuntimeError("测试通道故障")

    monkeypatch.setattr(recall, "vector_hits", search)
    response = client.post(f"/api/v1/conversations/{cid}/stream", headers=staff,
                           json={"question": "2024年净利润？", "mode": "fast"})
    events = _frames(response.text)
    if all_failed:
        assert events[-2]["data"]["code"] == "ALL_CHANNELS_FAILED"
        assert events[-1]["data"]["status"] == "FAILED"
    else:
        assert any(item["event"] == "status" and "降级" in item["data"]["message"] for item in events)
        assert events[-1]["data"]["status"] == "COMPLETED"


def test_cancellation_interrupts_model_process():
    started = monotonic()

    def check():
        if monotonic() - started >= 0.1:
            raise recall.Cancelled

    with pytest.raises(recall.Cancelled):
        run_model_process([sys.executable, "-c", "import time; time.sleep(10)"], "{}", 12, check)
    assert monotonic() - started < 5


def test_model_process_uses_utf8_even_with_a_legacy_parent_encoding(monkeypatch):
    monkeypatch.setenv("PYTHONIOENCODING", "cp1252")
    command = [sys.executable, "-c", "import sys; sys.stdout.write(sys.stdin.read())"]
    assert run_model_process(command, "金融知识库", 10) == "金融知识库"


def test_audit_failure_releases_foreground_without_sending_stream(conversation_app, monkeypatch):
    client, _, db, _, staff = conversation_app
    cid = _conversation(client, staff)

    def fail(request, status):
        raise PyMongoError("测试审计故障")

    monkeypatch.setattr(audit, "save_event", fail)
    response = client.post(f"/api/v1/conversations/{cid}/stream", headers=staff,
                           json={"question": "2024年净利润？", "mode": "fast"})
    assert response.status_code == 503
    assert response.json()["trace_id"] == response.headers["x-trace-id"]
    lock = client.app.state.query_lock
    assert lock.acquire(timeout=2)
    lock.release()
    assert db.rag_demo_turns.find_one({"conversation_id": cid})["status"] == "STOPPED"
