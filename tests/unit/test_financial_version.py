"""使用内存替身验证发布切换、失败保留、共享集合清理和权限。"""

from contextlib import nullcontext
from copy import deepcopy
from types import SimpleNamespace

import pytest

from app.adapters.bge_m3 import BgeEncoder
from app.adapters.ingest_model import IngestModel
from app.pipelines.ingest.worker import process
from app.repositories.financial_index import CHUNKS, SUBJECTS
from app.repositories.ingest_cleanup import clean_unpublished
from app.repositories.txt_index import TxtIndex
from app.repositories.txt_search import TxtSearch


class Vectors:
    def __init__(self):
        self.rows = {CHUNKS: {}, SUBJECTS: {}}
        self.missing = False

    def has_collection(self, name, **_):
        return name in self.rows

    def load_collection(self, *args, **kwargs):
        pass

    def insert(self, name, data, **_):
        self.rows[name].update({row["id"]: row for row in data})

    def get(self, name, ids, **_):
        return [deepcopy(self.rows[name][key]) for key in ids]

    def search(self, name, **options):
        if self.missing and options["anns_field"] == "bm25_sparse":
            return [[]]
        return [[{"entity": item} for item in self.rows[name].values() if item["version_id"] in options["filter"]]]

    def delete(self, name, **options):
        self.rows[name] = {k: v for k, v in self.rows[name].items() if v["version_id"] not in options["filter"]}


def test_full_version_switch(conversation_app, tmp_path, monkeypatch):
    client, _, db, admin, _ = conversation_app
    app = client.app.state
    app.upload_root = tmp_path
    config = SimpleNamespace(
        environment={"MONGO_URL": "fake", "MONGO_DB_NAME": "fake", "MILVUS_URL": "fake"}, timeout_seconds=5
    )
    vectors = Vectors()
    index = TxtIndex(config)
    index.mongo = lambda: nullcontext(db)
    index.milvus = lambda: nullcontext(vectors)
    app.txt_services = (IngestModel(config), TxtSearch(index))
    encoder = SimpleNamespace(
        model_id="BAAI/bge-m3", encode=lambda texts, check: [((1.0,) * 1024, ((1, 0.9),)) for t in texts]
    )
    monkeypatch.setattr(BgeEncoder, "configured", lambda c: encoder)
    files = {"file": ("report.json", b'{"text":"2024 revenue"}', "application/json")}
    result = client.post("/api/v1/knowledge-bases/bank/documents", files=files, headers=admin).json()
    old = result["task_id"]
    doc = result["document_id"]
    process(app, app.ingest_tasks.claim())
    key = {"_id": {"kb": "bank", "doc": doc}}

    def current():
        return db.rag_demo_txt_publications.find_one(key)

    assert current()["task_id"] == old
    url = f"/api/v1/documents/{doc}/reindex?kb_id=bank"
    vectors.missing = True
    client.post(url, json={"year": 2024}, headers=admin).raise_for_status()
    process(app, app.ingest_tasks.claim())
    clean_unpublished(app)
    assert current()["task_id"] == old
    assert {x["version_id"] for x in vectors.rows[CHUNKS].values()} == {old}
    vectors.missing = False
    new = client.post(url, json={"year": 2024}, headers=admin).json()["task_id"]
    process(app, app.ingest_tasks.claim())
    assert current()["task_id"] == new and current()["year"] == 2024
    assert db.rag_demo_publication_history.find_one({"_id": old})["publication"]["task_id"] == old
    assert len(vectors.rows[CHUNKS]) == 2
    assert client.post("/api/v1/knowledge-bases/bank/documents", files=files, headers=admin).json()["task_id"] == new
    client.delete(f"/api/v1/documents/{doc}?kb_id=bank", headers=admin).raise_for_status()
    assert all(not v for v in vectors.rows.values())
    assert not db.rag_demo_source_blocks.count_documents({"document_id": doc})


def test_missing_local_model_fails_closed():
    with pytest.raises(ValueError, match="BGE_M3_PATH"):
        BgeEncoder.configured(SimpleNamespace(environment={}))
