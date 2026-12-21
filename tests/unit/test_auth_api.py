from secrets import token_urlsafe

import mongomock
import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app

ORIGIN = {"Origin": "http://testserver"}
PASSWORD = "local-demo-test-credential"


@pytest.fixture
def client():
    app = create_app(mongomock.MongoClient().demo, secret=token_urlsafe(32),
                     origin="https://testserver", bootstrap=("root", PASSWORD))
    with TestClient(app, base_url="https://testserver") as client:
        yield client


def login(client, username="root", password=PASSWORD):
    response = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_login_rotation_logout_and_password(client):
    denied = client.get("/api/v1/auth/me")
    assert denied.status_code == 401
    assert denied.json()["trace_id"] == denied.headers["X-Trace-ID"]
    identity = login(client)
    old = client.cookies.get("rag_demo_refresh")
    assert client.post("/api/v1/auth/refresh", headers=ORIGIN).status_code == 403
    origin = {"Origin": "https://testserver"}
    assert client.post("/api/v1/auth/refresh", headers=origin).status_code == 200
    fresh = client.cookies.get("rag_demo_refresh")
    assert old != fresh
    assert client.post("/api/v1/auth/refresh", headers={
        **origin, "Cookie": f"rag_demo_refresh={old}",
    }).status_code == 401
    assert client.post("/api/v1/auth/logout", headers={**origin, **identity}).status_code == 204
    assert client.get("/api/v1/auth/me", headers=identity).status_code == 401
    identity = login(client)
    assert client.put("/api/v1/auth/password", headers=identity, json={
        "old_password": PASSWORD, "new_password": PASSWORD + "-new",
    }).status_code == 204
    assert client.get("/api/v1/auth/me", headers=identity).status_code == 401
    assert client.post("/api/v1/auth/refresh", headers=origin).status_code == 401


def test_disabling_revokes_sessions_without_reviving_them(client):
    admin = login(client)
    me = client.get("/api/v1/auth/me", headers=admin).json()
    assert client.patch(f"/api/v1/users/{me['id']}", headers=admin, json={"enabled": False}).status_code == 409
    created = client.post("/api/v1/users", headers=admin, json={"username": "staff", "password": PASSWORD})
    assert created.status_code == 201
    path = f"/api/v1/users/{created.json()['id']}"
    staff = login(client, "staff")
    assert client.get("/api/v1/users", headers=staff).status_code == 403
    assert client.patch(path, headers=admin, json={"enabled": False}).status_code == 200
    assert client.get("/api/v1/auth/me", headers=staff).status_code == 401
    assert client.post("/api/v1/auth/refresh", headers={"Origin": "https://testserver"}).status_code == 401
    assert client.patch(path, headers=admin, json={"enabled": True}).status_code == 200
    assert client.get("/api/v1/auth/me", headers=staff).status_code == 401
    assert client.post("/api/v1/auth/refresh", headers={"Origin": "https://testserver"}).status_code == 401
