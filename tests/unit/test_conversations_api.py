"""验证本人会话隔离、三轮记忆与失权隐藏。"""

import json
from contextlib import nullcontext
from datetime import UTC, datetime
from secrets import token_urlsafe
from types import SimpleNamespace

import mongomock
import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.pipelines.query.memory import select_memory
from app.repositories.conversations import Turn
from app.security.conversation_access import Reviewed

PASSWORD = "local-demo-test-credential"
BANK = "/api/v1/knowledge-bases/bank/grants"
ASK = "/api/v1/query/txt"


class FakeIndex:
    """按任务集合返回该文档的第一个切片，不访问真实向量服务。"""

    def __init__(self, db):
        self.db = db
        self.config = SimpleNamespace(timeout_seconds=1, environment={"EMBEDDING_MODEL": "m"})

    def mongo(self):
        return nullcontext(self.db)

    def milvus(self):
        return nullcontext(SimpleNamespace(search=self._search))

    @staticmethod
    def collection_name(task_id):
        return task_id

    def _search(self, name, **kwargs):
        chunk = self.db.rag_demo_txt_chunks.find_one({"task_id": name, "ordinal": 1})
        return [[{"id": 1, "distance": 1.0, "entity": {"chunk_id": chunk["chunk_id"]}}]]


class ModelSpy:
    """区分理解与选证调用，记录送入模型的内容。"""

    def __init__(self):
        self.requests = []
        self.understanding = {"intent": "KNOWLEDGE"}

    def embed(self, texts):
        return [(1.0,) for _ in texts]

    def request(self, endpoint, model, payload):
        self.requests.append(payload)
        if "sources" in payload["messages"][1]["content"]:
            return {"choices": [{"message": {"content": '{"matches":[{"source":1,"first":1,"last":1}]}'}}]}
        return {"choices": [{"message": {"content": json.dumps(self.understanding)}}]}


def _identity(client, name):
    response = client.post("/api/v1/auth/login", json={"username": name, "password": PASSWORD})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _understand_requests(model):
    """选证请求带 sources，其余为理解请求。"""
    return [item for item in model.requests if "sources" not in item["messages"][1]["content"]]


def _turn(index, **changes):
    fields = {"id": f"t{index}", "conversation_id": "c", "question": f"q{index}", "answer": "a",
              "status": "COMPLETED", "kb_ids": ["bank"], "sources": [], "cited": [],
              "memory_turn_ids": [], "trace_id": "tr", "created_at": datetime(2026, 1, 1, tzinfo=UTC)}
    return Turn(**{**fields, **changes})


@pytest.fixture
def conversation_app():
    db = mongomock.MongoClient().demo
    for doc in ("visible", "restricted"):
        publication = {
            "_id": {"kb": "bank", "doc": doc}, "knowledge_base_id": "bank", "document_id": doc,
            "status": "READY", "task_id": f"task-{doc}", "filename": f"{doc}.txt", "chunk_count": 1,
            "vector_collection": f"task-{doc}", "embedding_model": "m", "embedding_dimensions": 1,
            "index_kind": "legacy_dense",
        }
        db.rag_demo_txt_publications.insert_one(publication)
        db.rag_demo_txt_chunks.insert_one({
            **{key: publication[key] for key in ("knowledge_base_id", "document_id", "task_id")},
            "chunk_id": doc, "ordinal": 1, "paragraph": 1, "start_line": 1, "end_line": 1,
            "filename": f"{doc}.txt", "text": f"2024年净利润 {doc}",
        })
    model = ModelSpy()
    app = create_app(db, secret=token_urlsafe(32), origin="https://testserver", bootstrap=("root", PASSWORD),
                     txt_services=(model, SimpleNamespace(index=FakeIndex(db))), start_worker=False)
    with TestClient(app, base_url="https://testserver") as client:
        admin = _identity(client, "root")
        user = client.post("/api/v1/users", headers=admin, json={
            "username": "staff", "password": PASSWORD,
        }).json()["id"]
        client.put(BANK, headers=admin, json=[{
            "subject_type": "user", "subject_id": user, "level": "read",
        }]).raise_for_status()
        client.put("/api/v1/documents/restricted/permissions", headers=admin,
                   json={"mode": "restricted", "subjects": []}).raise_for_status()
        yield client, model, db, admin, _identity(client, "staff")


def test_memory_takes_three_recent_eligible_turns():
    turns = [_turn(index) for index in (4, 3, 2, 1)]
    assert [item.id for item in select_memory(turns, ("bank",), Reviewed(frozenset(), {}))] == ["t2", "t3", "t4"]
    broken = [_turn(4), _turn(3, status="FAILED"), _turn(2), _turn(1)]
    assert [item.id for item in select_memory(broken, ("bank",), Reviewed(frozenset(), {}))] == ["t4"]
    refused = [_turn(4), _turn(3, kind="NO_EVIDENCE"), _turn(2), _turn(1)]
    assert [item.id for item in select_memory(refused, ("bank",), Reviewed(frozenset(), {}))] == ["t4"]
    assert select_memory(turns, ("other",), Reviewed(frozenset(), {})) == ()
    assert select_memory(turns, ("bank",), Reviewed(frozenset({"t4"}), {})) == ()


def test_conversation_isolation_and_memory(conversation_app):
    client, model, _, admin, staff = conversation_app
    assert client.get("/api/v1/conversations").status_code == 401
    created = client.post("/api/v1/conversations", headers=staff, json={"kb_ids": ["bank"]})
    assert created.status_code == 201 and created.json()["title"] == "新建对话"
    cid = created.json()["id"]
    body = {"kb_ids": ["bank"], "mode": "fast", "conversation_id": cid}
    assert client.post(ASK, headers=staff, json={**body, "question": "2024年净利润？", "mode": None}).status_code == 422
    first = client.post(ASK, headers=staff, json={**body, "question": "2024年净利润？"})
    assert first.status_code == 200 and first.json()["kind"] == "EVIDENCE"
    assert first.json()["citations"][0]["document_id"] == "visible"
    client.post(ASK, headers=staff, json={**body, "question": "上一年呢？"}).raise_for_status()
    memory = json.loads(_understand_requests(model)[1]["messages"][1]["content"])
    assert [item["question"] for item in memory["history"]] == ["2024年净利润？"]
    assert "2024年净利润" in memory["history"][0]["answer"]
    turns = client.get(f"/api/v1/conversations/{cid}/turns", headers=staff).json()
    assert turns["total"] == 2
    assert [item["question"] for item in turns["items"]] == ["上一年呢？", "2024年净利润？"]
    assert [item["kind"] for item in turns["items"]] == ["EVIDENCE", "EVIDENCE"]
    assert turns["items"][0]["citations"][0]["n"] == 1
    listed = client.get("/api/v1/conversations", headers=staff).json()
    assert listed["total"] == 1 and listed["items"][0]["title"] == "2024年净利润？"
    assert client.get(f"/api/v1/conversations/{cid}/turns", headers=admin).status_code == 404
    assert client.get("/api/v1/conversations", headers=admin).json()["total"] == 0
    assert client.delete(f"/api/v1/conversations/{cid}", headers=admin).status_code == 404
    assert client.post(ASK, headers=staff, json={**body, "question": "2024年净利润？",
                                               "conversation_id": "missing"}).status_code == 404


def test_revocation_hides_turns_and_memory(conversation_app):
    client, model, _, admin, staff = conversation_app
    cid = client.post("/api/v1/conversations", headers=staff, json={"kb_ids": ["bank"]}).json()["id"]
    body = {"kb_ids": ["bank"], "mode": "fast", "conversation_id": cid}
    client.post(ASK, headers=staff, json={**body, "question": "2024年净利润？"}).raise_for_status()
    client.post(ASK, headers=staff, json={**body, "question": "2023年净利润？"}).raise_for_status()
    client.put("/api/v1/documents/visible/permissions", headers=admin,
               json={"mode": "restricted", "subjects": []}).raise_for_status()
    assert client.get(f"/api/v1/conversations/{cid}/turns", headers=staff).json()["total"] == 0
    assert client.get("/api/v1/conversations", headers=staff).json()["items"][0]["title"] == "新建对话"
    client.post(ASK, headers=staff, json={**body, "question": "2022年净利润？"}).raise_for_status()
    assert _understand_requests(model)[-1]["messages"][1]["content"] == "2022年净利润？"
    turns = client.get(f"/api/v1/conversations/{cid}/turns", headers=staff).json()
    assert turns["total"] == 1 and turns["items"][0]["citations"] == []


def test_deleted_source_marks_citation_unavailable(conversation_app):
    client, model, db, _, staff = conversation_app
    cid = client.post("/api/v1/conversations", headers=staff, json={"kb_ids": ["bank"]}).json()["id"]
    body = {"kb_ids": ["bank"], "mode": "fast", "conversation_id": cid}
    client.post(ASK, headers=staff, json={**body, "question": "2024年净利润？"}).raise_for_status()
    db.rag_demo_deletions.insert_one({
        "_id": {"kb": "bank", "doc": "visible"}, "knowledge_base_id": "bank", "document_id": "visible",
        "task_id": "task-visible", "filename": "visible.txt", "status": "DELETED",
    })
    turns = client.get(f"/api/v1/conversations/{cid}/turns", headers=staff).json()
    assert turns["total"] == 1 and turns["items"][0]["citations"][0]["available"] is False
    client.post(ASK, headers=staff, json={**body, "question": "2023年净利润？"}).raise_for_status()
    assert _understand_requests(model)[-1]["messages"][1]["content"] == "2023年净利润？"


def test_clarify_turn_stays_out_of_memory(conversation_app):
    client, model, _, _, staff = conversation_app
    cid = client.post("/api/v1/conversations", headers=staff, json={"kb_ids": ["bank"]}).json()["id"]
    body = {"kb_ids": ["bank"], "mode": "fast", "conversation_id": cid}
    model.understanding = {"intent": "KNOWLEDGE", "clarify": True}
    asked = client.post(ASK, headers=staff, json={**body, "question": "上一年呢？"})
    assert asked.status_code == 200 and asked.json()["kind"] == "CLARIFY" and asked.json()["citations"] == []
    model.understanding = {"intent": "KNOWLEDGE"}
    client.post(ASK, headers=staff, json={**body, "question": "2024年净利润？"}).raise_for_status()
    assert _understand_requests(model)[-1]["messages"][1]["content"] == "2024年净利润？"
    turns = client.get(f"/api/v1/conversations/{cid}/turns", headers=staff).json()
    assert [item["kind"] for item in turns["items"]] == ["EVIDENCE", "CLARIFY"]


def test_missing_year_is_refused_and_truncates_memory(conversation_app):
    client, model, _, _, staff = conversation_app
    cid = client.post("/api/v1/conversations", headers=staff, json={"kb_ids": ["bank"]}).json()["id"]
    body = {"kb_ids": ["bank"], "mode": "fast", "conversation_id": cid}
    client.post(ASK, headers=staff, json={**body, "question": "2024年净利润？"}).raise_for_status()
    refused = client.post(ASK, headers=staff, json={**body, "question": "2023年净利润？"})
    assert refused.json()["kind"] == "NO_EVIDENCE" and refused.json()["citations"] == []
    assert "2023" in refused.json()["answer"] and "2024" not in refused.json()["answer"]
    client.post(ASK, headers=staff, json={**body, "question": "2024年净利润？"}).raise_for_status()
    assert _understand_requests(model)[-1]["messages"][1]["content"] == "2024年净利润？"


def test_delete_conflict_and_scope(conversation_app):
    client, _, _, _, staff = conversation_app
    assert client.post("/api/v1/conversations", headers=staff, json={"kb_ids": ["bank", "bank"]}).status_code == 422
    assert client.post("/api/v1/conversations", headers=staff, json={"kb_ids": ["missing"]}).status_code == 404
    cid = client.post("/api/v1/conversations", headers=staff, json={"kb_ids": ["bank"]}).json()["id"]
    client.app.state.active_conversation = cid
    assert client.delete(f"/api/v1/conversations/{cid}", headers=staff).status_code == 409
    client.app.state.active_conversation = None
    assert client.delete(f"/api/v1/conversations/{cid}", headers=staff).status_code == 204
    assert client.get(f"/api/v1/conversations/{cid}/turns", headers=staff).status_code == 404
