from secrets import token_urlsafe

import mongomock
import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.repositories.txt_search import TxtEvidence

PASSWORD = "local-demo-test-credential"
QUESTION = "2024年净利润？"
BANK = "/api/v1/knowledge-bases/bank/grants"


class SearchSpy:
    def __init__(self):
        self.scopes = []

    def search(self, scope, vector, *, require_access):
        require_access()
        self.scopes.append(scope)
        return tuple(
            TxtEvidence("bank", doc, doc, f"{doc}.txt", 1, 1, 1, f"2024年净利润 {doc}")
            for doc in sorted(scope["bank"])
        )


class ModelSpy:
    def __init__(self):
        self.embeddings = []
        self.requests = []
        self.revoke = None

    def embed(self, texts):
        self.embeddings.append(texts)
        return [(1.0,)]

    def request(self, endpoint, model, payload):
        self.requests.append(payload)
        if self.revoke:
            self.revoke()
        return {"choices": [{"message": {"content": '{"matches":[{"source":1,"first":1,"last":1}]}'}}]}


def _identity(client, name):
    response = client.post("/api/v1/auth/login", json={"username": name, "password": PASSWORD})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def protected_app():
    db = mongomock.MongoClient().demo
    for kb, doc in (("bank", "visible"), ("bank", "restricted"), ("unlisted", "other")):
        publication = {
            "_id": {"kb": kb, "doc": doc}, "knowledge_base_id": kb, "document_id": doc, "status": "READY",
            "task_id": f"task-{doc}", "filename": f"{doc}.txt", "chunk_count": 1,
        }
        db.rag_demo_txt_publications.insert_one(publication)
        db.rag_demo_txt_chunks.insert_one({
            **{key: publication[key] for key in ("knowledge_base_id", "document_id", "task_id")},
            "chunk_id": doc, "ordinal": 1, "paragraph": 1, "start_line": 1, "end_line": 1, "text": doc,
            "search_text": "internal metadata",
        })
    model, search = ModelSpy(), SearchSpy()
    app = create_app(db, secret=token_urlsafe(32), origin="https://testserver", bootstrap=("root", PASSWORD),
                     txt_services=(model, search))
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
        yield client, model, search, admin, _identity(client, "staff")


def test_experiment_scope_and_switches(protected_app):
    client, model, search, admin, staff = protected_app
    path = "/api/v1/retrieval/experiments"
    body = {"kb_ids": ["bank"], "question": QUESTION}
    assert client.post(path, headers=staff, json=body).status_code == 404
    for fields, status in [({"kb_ids": []}, 422), ({"kb_ids": ["missing"]}, 404),
                           ({"channels": ["web"]}, 422), ({"channels": ["bm25"], "hyde": "on"}, 422)]:
        assert client.post(path, headers=admin, json={**body, **fields}).status_code == status
    assert not model.requests and not search.scopes


def test_mixed_scope_and_hidden_documents_never_enter_query(protected_app):
    client, model, search, admin, staff = protected_app
    assert client.get("/api/v1/documents/visible/chunks").status_code == 401
    assert client.get("/api/v1/documents/restricted/chunks", headers=staff).status_code == 404
    assert client.get("/api/v1/knowledge-bases", headers=staff).json() == [{"id": "bank", "can_manage": False}]
    page = client.get("/api/v1/knowledge-bases/bank/documents", headers=staff).json()
    assert page["total"] == 1 and page["items"][0]["document_id"] == "visible"
    content = client.get("/api/v1/documents/visible/chunks", headers=staff).json()
    assert content["items"][0]["text"] == "visible"
    assert "search_text" not in content["items"][0]
    path = "/api/v1/query/txt"
    mixed = client.post(path, headers=staff, json={"question": QUESTION, "kb_ids": ["bank", "unlisted"]})
    assert mixed.status_code == 404 and not model.embeddings and not search.scopes
    result = client.post(path, headers=staff, json={"question": QUESTION, "kb_ids": ["bank"]})
    assert result.status_code == 200
    assert search.scopes == [{"bank": frozenset({"visible"})}]
    assert "restricted" not in str(model.requests)
    assert result.json()["citations"][0]["document_id"] == "visible"
    assert client.get("/api/v1/audit-events", headers=staff).status_code == 403
    audit = client.get("/api/v1/audit-events", headers=admin, params={
        "trace_id": result.headers["X-Trace-ID"],
    }).json()
    assert audit["total"] == 1 and audit["items"][0]["action"] == "query_documents"
    assert QUESTION not in str(audit) and PASSWORD not in str(audit)


def test_revocation_after_model_request_blocks_answer_and_later_reads(protected_app):
    client, model, _, admin, staff = protected_app
    model.revoke = lambda: client.put(BANK, headers=admin, json=[]).raise_for_status()
    result = client.post("/api/v1/query/txt", headers=staff, json={"question": QUESTION, "kb_ids": ["bank"]})
    assert result.status_code == 403
    assert result.json()["code"] == "ACCESS_REVOKED"
    assert "citations" not in result.json()
    assert client.get("/api/v1/documents/visible/chunks", headers=staff).status_code == 404


def test_out_of_scope_candidate_stops_before_chat_model(protected_app, monkeypatch):
    client, model, search, _, staff = protected_app
    hidden = TxtEvidence("bank", "restricted", "hidden", "hidden.txt", 1, 1, 1, "hidden")
    monkeypatch.setattr(search, "search", lambda *args, **kwargs: (hidden,))
    result = client.post("/api/v1/query/txt", headers=staff, json={"question": QUESTION, "kb_ids": ["bank"]})
    assert result.status_code == 503
    assert not model.requests
