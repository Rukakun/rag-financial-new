"""逐项校对 SP-02、06、07、09、12 与当前兼容接口的 HTTP 契约。"""

import json

import pymupdf
import pytest
from pymongo.errors import OperationFailure

from app.api import document_files
from app.api.main import build_http_app
from app.pipelines.ingest.upload_files import figure_path, original_path


# 方法、路径、成功状态码及 JSON 模型或媒体类型。空响应使用 -。
OPERATIONS = """
GET /health 200 Health
GET /knowledge-bases 200 KnowledgeBase[]
POST /knowledge-bases 201 SavedKnowledgeBase
PUT /knowledge-bases/{kb_id} 200 SavedKnowledgeBase
DELETE /knowledge-bases/{kb_id} 204 -
GET /knowledge-bases/{kb_id}/documents 200 DocumentPage
POST /knowledge-bases/{kb_id}/documents 200,202 UploadResult
GET /documents/{document_id} 200 Document
POST /documents/{document_id}/reindex 202 IngestTask
DELETE /documents/{document_id} 204 -
GET /documents/{document_id}/chunks 200 ChunkPage
GET /documents/{document_id}/file 200 application/pdf,text/plain
GET /documents/{document_id}/file/pages/{page} 200 image/png
GET /documents/{document_id}/assets/{asset_id} 200 image/png
GET /tasks/{task_id} 200 IngestTask
POST /tasks/{task_id}/cancel 200 IngestTask
POST /retrieval/experiments 200 ExperimentResult
POST /conversations 201 ConversationView
GET /conversations 200 ConversationPage
GET /conversations/{conversation_id}/turns 200 TurnPage
DELETE /conversations/{conversation_id} 204 -
POST /conversations/{conversation_id}/stream 200 text/event-stream
POST /auth/login 200 LoginResult
POST /auth/refresh 200 LoginResult
POST /auth/logout 204 -
GET /auth/me 200 UserSummary
PUT /auth/password 204 -
GET /users 200 UserPage
POST /users 201 UserSummary
PATCH /users/{user_id} 200 UserSummary
PUT /users/{user_id}/password 204 -
GET /groups 200 GroupPage
POST /groups 201 Group
PATCH /groups/{group_id} 200 Group
DELETE /groups/{group_id} 204 -
GET /knowledge-bases/{kb_id}/grants 200 Grant[]
PUT /knowledge-bases/{kb_id}/grants 200 Grant[]
GET /documents/{document_id}/permissions 200 DocumentRule
PUT /documents/{document_id}/permissions 200 DocumentRule
GET /audit-events 200 AuditPage
POST /query/txt 200 TxtQueryResult
"""


@pytest.fixture(scope="module")
def schema():
    return build_http_app().openapi()


def reference(model):
    return "#/components/schemas/" + model


def operation(schema, path, method):
    return schema["paths"]["/api/v1" + path][method.lower()]


def test_schema_operation_inventory(schema):
    expected = {(method.lower(), "/api/v1" + path)
                for method, path, _, _ in map(str.split, OPERATIONS.strip().splitlines())}
    assert {(method, path) for path, methods in schema["paths"].items() for method in methods} == expected
    assert schema["components"]["securitySchemes"]["RefreshCookie"] == {
        "type": "apiKey", "in": "cookie", "name": "rag_demo_refresh",
    }
    for path, required in (("/auth/login", False), ("/auth/refresh", True), ("/auth/logout", True)):
        params = operation(schema, path, "POST")["parameters"]
        assert any(p["name"] == "Origin" and p["in"] == "header" and p["required"] == required for p in params)
    upload = operation(schema, "/knowledge-bases/{kb_id}/documents", "POST")
    assert upload["requestBody"]["content"].keys() == {"multipart/form-data"}
    assert {"400", "404", "409", "413", "422"} <= upload["responses"].keys()


@pytest.mark.parametrize("method,path,codes,body", [row.split() for row in OPERATIONS.strip().splitlines()])
def test_operation_contract(schema, method, path, codes, body):
    op = operation(schema, path, method)
    expected_security = {"RefreshCookie": []} if path == "/auth/refresh" else {"HTTPBearer": []}
    if path in {"/health", "/auth/login"}:
        assert not op.get("security")
    else:
        assert op["security"] == [expected_security]
    responses = op["responses"]
    assert {code for code in responses if code.startswith("2")} == set(codes.split(","))
    for code in codes.split(","):
        assert_success_content(responses[code].get("content", {}), body)
    assert {"500", "503"} <= responses.keys()
    if path != "/health":
        assert "401" in responses
        assert "WWW-Authenticate" in responses["401"]["headers"]
    for code, response in responses.items():
        assert response["headers"]["X-Trace-ID"]["required"]
        if int(code) >= 400:
            model = "Health" if path == "/health" and code == "503" else "Error"
            assert response["content"]["application/json"]["schema"]["$ref"] == reference(model)


def assert_success_content(content, body):
    """核对空响应、文件和 SSE，以及普通 JSON 模型引用。"""
    if body == "-":
        assert not content
    elif "/" in body:
        assert content.keys() == set(body.split(","))
        assert all(item["schema"]["type"] == "string" for item in content.values())
        if body != "text/event-stream":
            assert all(item["schema"]["format"] == "binary" for item in content.values())
    else:
        value = content["application/json"]["schema"]
        if body.endswith("[]"):
            assert value["type"] == "array"
            assert value["items"]["$ref"] == reference(body[:-2])
        else:
            assert value["$ref"] == reference(body)


def assert_http(schema, path, method, response, status):
    """用实际 HTTP 响应校对状态码、媒体类型与追踪头。"""
    assert response.status_code == status
    documented = operation(schema, path, method)["responses"][str(status)]
    assert set(name.lower() for name in documented["headers"]) <= response.headers.keys()
    if status == 204:
        assert response.content == b""
        return
    mime = response.headers["content-type"].split(";")[0]
    assert mime in documented["content"]
    if mime == "application/json" and "trace_id" in response.json():
        assert response.json()["trace_id"] == response.headers["X-Trace-ID"]
    if status >= 400 and path != "/health":
        assert response.json().keys() == {"code", "message", "trace_id"}


def test_auth_validation_and_health_responses(schema, conversation_app, monkeypatch):
    client, _, db, _, staff = conversation_app
    assert client.app.openapi() == schema
    assert client.get("/openapi.json").status_code == 404
    assert_http(schema, "/auth/me", "GET", client.get("/api/v1/auth/me"), 401)
    assert_http(schema, "/users", "GET", client.get("/api/v1/users", headers=staff), 403)
    assert_http(schema, "/auth/login", "POST", client.post("/api/v1/auth/login", json={}), 422)
    assert_http(schema, "/health", "GET", client.get("/api/v1/health"), 200)

    def unavailable(*_):
        raise OperationFailure("模拟数据库不可用")

    monkeypatch.setattr(db, "command", unavailable)
    response = client.get("/api/v1/health")
    assert_http(schema, "/health", "GET", response, 503)
    assert response.json()["status"] == "unavailable"
    origin = {"Origin": "https://testserver"}
    refresh = client.post("/api/v1/auth/refresh", headers=origin)
    assert_http(schema, "/auth/refresh", "POST", refresh, 200)
    identity = {"Authorization": "Bearer " + refresh.json()["access_token"]}
    logout = client.post("/api/v1/auth/logout", headers={**origin, **identity})
    assert_http(schema, "/auth/logout", "POST", logout, 204)


def test_upload_and_file_responses(schema, conversation_app, tmp_path):
    client, _, db, admin, staff = conversation_app
    client.app.state.upload_root = tmp_path
    upload = "/knowledge-bases/{kb_id}/documents"
    for status in (202, 200):
        response = client.post("/api/v1/knowledge-bases/bank/documents", headers=admin,
                               files={"file": ("report.md", b"demo")})
        assert_http(schema, upload, "POST", response, status)
        assert response.json()["duplicate"] is (status == 200)
    task_id, asset_id = "a" * 32, "b" * 32
    db.rag_demo_txt_publications.update_one({"document_id": "visible"}, {"$set": {"task_id": task_id}})
    original = original_path(tmp_path, task_id, "visible.txt")
    original.parent.mkdir(parents=True, exist_ok=True)
    original.write_bytes(b"demo")
    response = client.get("/api/v1/documents/visible/file", headers=staff)
    assert_http(schema, "/documents/{document_id}/file", "GET", response, 200)
    assert response.content == b"demo"

    db.rag_demo_txt_chunks.update_one({"chunk_id": "visible"},
                                     {"$set": {"task_id": task_id, "asset_id": asset_id}})
    asset = figure_path(tmp_path, task_id, asset_id)
    asset.parent.mkdir(parents=True, exist_ok=True)
    asset.write_bytes(b"stub PNG")
    response = client.get(f"/api/v1/documents/visible/assets/{asset_id}", headers=staff)
    assert_http(schema, "/documents/{document_id}/assets/{asset_id}", "GET", response, 200)
    assert response.content == b"stub PNG"


def test_pdf_page_is_authorized_bounded_and_matches_original(schema, conversation_app, tmp_path, monkeypatch):
    client, _, db, _, staff = conversation_app
    client.app.state.upload_root = tmp_path
    task_id = "a" * 32
    publication = {"document_id": "visible"}
    db.rag_demo_txt_publications.update_one(publication, {"$set": {"task_id": task_id, "filename": "report.pdf"}})
    original = original_path(tmp_path, task_id, "report.pdf")
    with pymupdf.open() as pdf:
        pdf.new_page()
        pdf.new_page().draw_rect(pymupdf.Rect(0, 0, 50, 50), fill=(1, 0, 0))
        pdf.save(original)
    endpoint = "/documents/{document_id}/file/pages/{page}"
    path = "/api/v1/documents/visible/file/pages/"
    response = client.get(path + "2", params={"kb_id": "bank"}, headers=staff)
    assert_http(schema, endpoint, "GET", response, 200)
    assert response.headers["X-PDF-Pages"] == "2"
    assert response.headers["Cache-Control"] == "no-store"
    pixels = pymupdf.Pixmap(response.content)
    assert max(pixels.width, pixels.height) <= 1600
    assert pixels.pixel(20, 20) == (255, 0, 0)
    assert_http(schema, endpoint, "GET", client.get(path + "3", headers=staff), 422)
    assert_http(schema, endpoint, "GET", client.get(path + "0", headers=staff), 422)
    assert_http(schema, endpoint, "GET", client.get(path + "2"), 401)
    render = document_files.render_pdf_page

    def revoke_after_render(*args):
        result = render(*args)
        db.rag_demo_knowledge_base_grants.delete_many({})
        return result

    monkeypatch.setattr(document_files, "render_pdf_page", revoke_after_render)
    assert_http(schema, endpoint, "GET", client.get(path + "2", headers=staff), 403)
    assert_http(schema, endpoint, "GET", client.get(path + "2", headers=staff), 404)


def test_sse_response_matches_schema(schema, conversation_app):
    client, _, _, _, staff = conversation_app
    response = client.post("/api/v1/conversations", headers=staff, json={"kb_ids": ["bank"]})
    cid = response.json()["id"]
    response = client.post(f"/api/v1/conversations/{cid}/stream", headers=staff,
                           json={"question": "2024年净利润？", "mode": "fast"})
    assert_http(schema, "/conversations/{conversation_id}/stream", "POST", response, 200)
    frames = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    assert frames[-1]["data"]["status"] == "COMPLETED"
    assert {frame["trace_id"] for frame in frames} == {response.headers["X-Trace-ID"]}
