import pytest
from secrets import token_urlsafe

import mongomock
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.security.access_scope import ScopeDenied, calculate_scope

PASSWORD = "local-demo-test-credential"


def _login(client, username):
    result = client.post("/api/v1/auth/login", json={"username": username, "password": PASSWORD})
    return {"Authorization": f"Bearer {result.json()['access_token']}"}


def test_group_and_user_grants_are_combined_and_document_rules_only_restrict():
    db = mongomock.MongoClient().demo
    for kb, doc in (("bank", "public"), ("bank", "appendix"), ("hidden", "private")):
        db.rag_demo_txt_publications.insert_one({
            "_id": {"kb": kb, "doc": doc}, "knowledge_base_id": kb, "document_id": doc, "status": "READY",
        })
    app = create_app(db, secret=token_urlsafe(32), origin="https://testserver",
                     bootstrap=("root", PASSWORD))
    with TestClient(app, base_url="https://testserver") as client:
        admin = _login(client, "root")
        staff = client.post("/api/v1/users", headers=admin, json={
            "username": "staff", "password": PASSWORD,
        }).json()["id"]
        group = client.post("/api/v1/groups", headers=admin, json={"name": "research"}).json()["id"]
        client.patch(f"/api/v1/users/{staff}", headers=admin, json={"group_ids": [group]}).raise_for_status()
        group_subject = {"subject_type": "group", "subject_id": group}
        user_subject = {"subject_type": "user", "subject_id": staff}
        grants = "/api/v1/knowledge-bases/bank/grants"
        rule = "/api/v1/documents/appendix/permissions"
        client.put(rule, headers=admin, json={"mode": "restricted", "subjects": [group_subject]}).raise_for_status()
        policy = app.state.permissions
        account = app.state.accounts.find(_id=staff)
        with pytest.raises(ScopeDenied):
            calculate_scope(policy, account, "read", ("bank",))
        group_grant = {**group_subject, "level": "manage"}
        user_grant = {**user_subject, "level": "read"}
        client.put(grants, headers=admin, json=[group_grant, user_grant]).raise_for_status()
        assert calculate_scope(policy, account, "read", ("bank",)).document_ids["bank"] == {"public", "appendix"}
        with pytest.raises(ScopeDenied):
            calculate_scope(policy, account, "manage", ("bank",))
        with pytest.raises(ScopeDenied):
            calculate_scope(policy, account, "read", ("bank", "hidden"))
        normal = _login(client, "staff")
        assert client.put(grants, headers=normal, json=[]).status_code == 403
        assert client.put(grants, headers=admin, json=[group_grant, group_grant]).status_code == 422
        client.delete(f"/api/v1/groups/{group}", headers=admin).raise_for_status()
        assert calculate_scope(policy, account, "read", ("bank",)).document_ids["bank"] == {"public"}
        client.put(grants, headers=admin, json=[]).raise_for_status()
        with pytest.raises(ScopeDenied):
            calculate_scope(policy, account, "read", ("bank",))
