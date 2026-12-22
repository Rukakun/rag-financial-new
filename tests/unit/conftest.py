"""单元测试共享夹具：建立含可见与受限文档的演示应用，不访问真实服务。"""

import json
from contextlib import nullcontext
from secrets import token_urlsafe
from types import SimpleNamespace

import mongomock
import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app

PASSWORD = "local-demo-test-credential"
BANK = "/api/v1/knowledge-bases/bank/grants"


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


def identity_headers(client, name):
    """按用户名登录并返回带访问凭据的请求头。"""
    response = client.post("/api/v1/auth/login", json={"username": name, "password": PASSWORD})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def conversation_app():
    """产出测试客户端、模型替身、内存库与管理员和员工两套身份头。"""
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
        admin = identity_headers(client, "root")
        user = client.post("/api/v1/users", headers=admin, json={
            "username": "staff", "password": PASSWORD,
        }).json()["id"]
        client.put(BANK, headers=admin, json=[{
            "subject_type": "user", "subject_id": user, "level": "read",
        }]).raise_for_status()
        client.put("/api/v1/documents/restricted/permissions", headers=admin,
                   json={"mode": "restricted", "subjects": []}).raise_for_status()
        yield client, model, db, admin, identity_headers(client, "staff")
