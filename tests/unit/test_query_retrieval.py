"""固定排名、两跳边界、假设文档隔离和降级回归。"""

from contextlib import nullcontext
from types import SimpleNamespace

import mongomock

import pytest

from app.pipelines.query.live_graph import live_graph
from app.pipelines.query.nodes import a_understand_query, b_enhance_query, d_rank_evidence
from app.pipelines.query.plan import Options
from app.pipelines.query.ranking import apply_scores, fuse
from app.pipelines.query.recall import AccessInterrupted, AllFailed, RecallList, attempt
from app.pipelines.query import recall
from app.repositories.query_graph import paths
from app.repositories.query_sources import Edge, Hit, publications, vector_hits


def test_comparison_year_matches_only_authorized_reports_with_that_column():
    db = mongomock.MongoClient().demo
    for doc in ("annual", "legacy", "secret"):
        row = dict(knowledge_base_id="kb", task_id=doc, document_id=doc, year=2024,
                   status="READY", vector_collection=doc, embedding_model="m", embedding_dimensions=1)
        if doc != "legacy":
            row["table_years"] = [2023, 2024]
        db.rag_demo_txt_publications.insert_one(row)
    index = SimpleNamespace(mongo=lambda: nullcontext(db))
    scope = SimpleNamespace(document_ids={"kb": {"annual", "legacy"}})
    assert [row.document_id for row in publications(index, scope, [2023])] == ["annual"]
    assert len(publications(index, scope, [2024])) == 2
    assert not publications(index, scope, [2022])


def test_hidden_documents_excluded_before_all_three_searches():
    db = mongomock.MongoClient().demo
    for doc in ("visible", "secret"):
        scope = dict(knowledge_base_id="kb", task_id=doc, document_id=doc)
        db.rag_demo_txt_publications.insert_one(dict(
            **scope, status="READY", vector_collection=doc, embedding_model="m",
            embedding_dimensions=1, index_kind="bge_m3"))
        db.rag_demo_txt_chunks.insert_one(dict(**scope, ordinal=1, chunk_id=doc, text=doc,
                                               paragraph=1, start_line=1, end_line=1, filename=doc))
    calls = []

    def search(name, **kwargs):
        calls.append((name, kwargs["anns_field"]))
        return [[{"id": 1, "distance": 1, "entity": {"chunk_id": name}}]]

    index = SimpleNamespace(mongo=lambda: nullcontext(db), collection_name=lambda task: task,
                            config=SimpleNamespace(timeout_seconds=1),
                            milvus=lambda: nullcontext(SimpleNamespace(search=search)))
    rows = publications(index, SimpleNamespace(document_ids={"kb": {"visible"}}), [])
    services = SimpleNamespace(check=lambda: None, index=index)
    for channel in ("dense", "sparse", "bm25"):
        encoded = "测试" if channel == "bm25" else {"bge_m3": ("m", [1], [(1, 1)])}
        assert vector_hits(services, rows, channel, encoded, 15)[0].text == "visible"
    assert calls == [("visible", field) for field in ("vector", "learned_sparse", "bm25_sparse")]


def test_rrf_and_invalid_rerank():
    def hits(keys):
        return RecallList("ok", hits=tuple(Hit(key, key, 1) for key in keys))

    lists = {"dense.raw": hits("AAB"), "sparse.raw": hits("BA"), "bm25.raw": hits("AC")}
    ranking, _ = fuse(lists, 60)
    assert [item.key for item in ranking] == list("ABC")
    assert [item.fused_score for item in ranking] == pytest.approx(
        [0.048915918, 0.032522475, 0.016129032], abs=1e-9)
    with pytest.raises(ValueError):
        apply_scores(ranking, [(1, 1), (1, 0.8), (0, 0.1)])
    assert all(item.rerank_rank is None for item in ranking)
    apply_scores(ranking, [(1, 1), (2, 0.8), (0, 0.1)])
    assert [item.rerank_rank for item in ranking] == [3, 1, 2]


def test_graph_requires_two_visible_same_library_edges():
    first = ("kb", Edge("A", "to", "B", "one", "AB"), Hit("one", "AB", 1))
    second = ("other", Edge("B", "to", "C", "two", "BC"), Hit("two", "BC", 1))
    assert not paths([first, second], ["A"], 2, 10)
    result = paths([first, ("kb", *second[1:])], ["A"], 2, 10)
    assert [edge.key for edge in result[0].path] == ["one", "two"]


def test_live_graph_keeps_hypothesis_out_of_rerank_and_answer(monkeypatch):
    services = SimpleNamespace(check=lambda: None, scope=None, index=SimpleNamespace(config=None), model=None)
    monkeypatch.setattr(a_understand_query, "complete", lambda *_: '{"intent":"KNOWLEDGE"}')
    monkeypatch.setattr(b_enhance_query, "complete", lambda *_: "虚构900万元")
    monkeypatch.setattr(recall, "publications", lambda *_: [SimpleNamespace(index_kind="bge_m3")])
    encoded = []
    monkeypatch.setattr(recall, "encode", lambda s, k, texts: encoded.extend(texts) or [1, 2])
    monkeypatch.setattr(recall, "vector_hits", lambda *_: [Hit("A", "原文", 1)])
    reranked = []
    monkeypatch.setattr(d_rank_evidence, "rerank", lambda c, q, texts, **_: reranked.extend(texts) or [(4, 1)])
    state = live_graph.invoke({"question": "问题", "options": Options(channels=["dense"], hyde="on"),
                               "experiment": False, "services": services})
    assert encoded == ["问题", "虚构900万元"]
    assert reranked == ["原文"]
    assert state["rerank_status"] == "failed"
    assert "900" not in str((state["context"], state["answer"]))
    assert state["lists"]["dense.hyde"].status == "ok"


def test_access_failures_and_no_working_channel(monkeypatch):
    def interrupted():
        raise AccessInterrupted

    with pytest.raises(AccessInterrupted):
        attempt(interrupted)
    monkeypatch.setattr(recall, "web_hits", lambda *_, **__: 1 / 0)
    services = SimpleNamespace(check=lambda: None, index=SimpleNamespace(config=None), model=None)
    monkeypatch.setattr(a_understand_query, "complete", lambda *_: '{"intent":"CHAT"}')
    with pytest.raises(AllFailed):
        live_graph.invoke({"question": "你好", "options": Options(channels=["web"], web=True),
                           "experiment": True, "services": services})


def test_legacy_indexes_do_not_mask_dense_failure(monkeypatch):
    services = SimpleNamespace(check=lambda: None, scope=None, index=SimpleNamespace(config=None), model=None)
    monkeypatch.setattr(a_understand_query, "complete", lambda *_: '{"intent":"KNOWLEDGE"}')
    monkeypatch.setattr(recall, "publications", lambda *_: [SimpleNamespace(index_kind="legacy_dense")])
    options = Options(mode="fast", channels=["sparse", "bm25"])
    state = {"question": "问题", "options": options, "experiment": True, "services": services}
    result = live_graph.invoke(state)
    assert result["lists"]["sparse.raw"].reason == "NO_COMPATIBLE_INDEX"
    assert result["lists"]["bm25.raw"].status == "skipped"
    monkeypatch.setattr(recall, "encode", lambda *_: [None])

    def failed(*_):
        raise RuntimeError("Milvus unavailable")

    monkeypatch.setattr(recall, "vector_hits", failed)
    with pytest.raises(AllFailed):
        live_graph.invoke({**state, "options": Options(mode="fast", channels=["dense", "sparse", "bm25"])})
