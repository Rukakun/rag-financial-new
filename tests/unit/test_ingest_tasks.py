"""覆盖上传去重、任务取消与启动恢复。"""

from concurrent.futures import ThreadPoolExecutor

import mongomock
from fastapi.testclient import TestClient

from app.api.main import create_app


def test_upload_dedup_cancel_and_restart(tmp_path):
    db = mongomock.MongoClient()["test_tasks"]
    settings = dict(secret="a" * 32, origin="https://testserver", bootstrap=("root", "password-123"),
                    upload_root=tmp_path, start_worker=False)
    with TestClient(create_app(db, **settings)) as client:
        login = client.post("/api/v1/auth/login", json={"username": "root", "password": "password-123"})
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}

        def create_library():
            return client.post("/api/v1/knowledge-bases", headers=headers, json={"name": "Reports"}).json()["id"]

        def upload(kb):
            return client.post(f"/api/v1/knowledge-bases/{kb}/documents", headers=headers,
                               files={"file": ("report.txt", b"sample")})

        first, second = create_library(), create_library()
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(upload, (first, first)))
        assert sorted(response.status_code for response in results) == [200, 202]
        task_id = results[0].json()["task_id"]
        assert results[1].json()["task_id"] == task_id
        other = upload(second)
        assert other.status_code == 202 and other.json()["task_id"] != task_id
        cancel = f"/api/v1/tasks/{task_id}/cancel"
        assert client.post(cancel, headers=headers).json()["status"] == "CANCELLED"
        assert client.post(cancel, headers=headers).json()["status"] == "CANCELLED"
        retried = upload(first)
        assert retried.status_code == 202 and retried.json()["task_id"] != task_id

    with TestClient(create_app(db, **settings)) as client:
        path = "/api/v1/tasks/" + retried.json()["task_id"]
        interrupted = client.get(path, headers=headers).json()
        assert interrupted["status"] == "FAILED" and interrupted["error_code"] == "INTERRUPTED"
        assert upload(first).status_code == 202


def test_deletion_record_hides_ready_document_and_allows_retry(tmp_path):
    db = mongomock.MongoClient()["test_deletion"]
    app = create_app(db, secret="a" * 32, origin="https://testserver", bootstrap=("root", "password-123"),
                     upload_root=tmp_path, start_worker=False)
    with TestClient(app) as client:
        login = client.post("/api/v1/auth/login", json={"username": "root", "password": "password-123"}).json()
        headers = {"Authorization": "Bearer " + login["access_token"]}
        kb = client.post("/api/v1/knowledge-bases", headers=headers, json={"name": "Reports"}).json()["id"]
        resource = client.post(f"/api/v1/knowledge-bases/{kb}/documents", headers=headers,
                               files={"file": ("report.txt", b"text")}).json()
        doc = resource["document_id"]
        task_id = resource["task_id"]
        key = {"kb": kb, "doc": doc}
        published = {"_id": key, **resource, "knowledge_base_id": kb, "status": "READY", "filename": "report.txt"}
        path = f"/api/v1/documents/{doc}"
        db.rag_demo_txt_publications.insert_one(published)
        assert client.get(path, headers=headers).status_code == 200
        db.rag_demo_deletions.insert_one({**published, "actor_id": login["user"]["id"],
                                         "status": "DELETING", "indexed": False, "graph": False})
        assert client.get(path, headers=headers).status_code == 404
        assert client.delete(path, headers=headers).status_code == 204
        assert not db.rag_demo_txt_publications.find_one({"_id": key})
        assert not (tmp_path / f"{task_id}.txt").exists()
        assert client.delete(path, headers=headers).status_code == 204
