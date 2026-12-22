"""写入与回读当前版本，包括原始结构和主体。"""

from dataclasses import asdict
from math import isclose

from bson import BSON

from app.pipelines.ingest.document_metadata import subject_texts
from . import financial_index as fi


def write(index, db, client, state, timeout):
    timeout = max(timeout, 30)
    chunks, subjects = fi.collections(state.embedding_model_id)
    scope = index.scope(state)
    db.rag_demo_txt_chunks.create_index([("task_id", 1), ("ordinal", 1)])
    db.rag_demo_txt_chunks.create_index([("task_id", 1), ("chunk_id", 1)])
    db.rag_demo_source_blocks.create_index([("task_id", 1), ("paragraph", 1)])
    db.rag_demo_index_versions.insert_one({"_id": state.task_id, **scope, "model": state.embedding_model_id})
    for name in (chunks, subjects):
        fi.ensure(client, name, max(60, timeout))
    items = [
        fi.record(state, v, text)
        for v, text in zip(state.subject_embeddings, subject_texts(state).values(), strict=True)
    ]
    client.insert(subjects, items, timeout=timeout)
    for start in range(0, len(state.blocks), 128):
        if state.require_ingest_access:
            state.require_ingest_access()
        db.rag_demo_source_blocks.insert_many([{**scope, **asdict(b)} for b in state.blocks[start : start + 128]])
    rows = index.chunk_rows(state)
    for start in range(0, len(state.chunks), 64):
        if state.require_ingest_access:
            state.require_ingest_access()
        batch = state.embeddings[start : start + 64]
        records = [next(rows) for _ in batch]
        db.rag_demo_txt_chunks.insert_many(records)
        client.insert(
            chunks,
            [fi.record(state, v, r["search_text"], r["ordinal"]) for v, r in zip(batch, records, strict=True)],
            timeout=timeout,
        )


def verify(db, client, index, state, timeout):
    timeout = max(timeout, 30)
    stored = db.rag_demo_txt_chunks.find(index.scope(state)).sort("ordinal", 1).batch_size(100)
    for actual, expected in zip(stored, index.chunk_rows(state), strict=True):
        if actual != BSON.encode(expected).decode():
            raise ValueError("切片来源回读不一致")
    blocks = db.rag_demo_source_blocks.find(index.scope(state), {"_id": 0}).sort("paragraph", 1).batch_size(100)
    for actual, block in zip(blocks, state.blocks, strict=True):
        if actual != BSON.encode({**index.scope(state), **asdict(block)}).decode():
            raise ValueError("原始表格或段落回读不一致")
    chunks, subjects = fi.collections(state.embedding_model_id)
    for name, embeddings, texts in [
        (chunks, state.embeddings, [v.text for v in state.search_texts]),
        (subjects, state.subject_embeddings, list(subject_texts(state).values())),
    ]:
        for start in range(0, len(embeddings), 32):
            if state.require_ingest_access and start % 256 == 0:
                state.require_ingest_access()
            records = [
                fi.record(state, v, texts[j], j + 1 if name == chunks else None)
                for j, v in enumerate(embeddings[start : start + 32], start)
            ]
            expected = {r["id"]: r for r in records}
            found = client.get(
                name, ids=list(expected), output_fields=list(records[0]), consistency_level="Strong", timeout=timeout
            )
            for row in found:
                target = expected.pop(row["id"])
                for key in ("dense_vector", "sparse_vector"):
                    a, b = row.pop(key), target.pop(key)
                    if key == "sparse_vector":
                        a, b = sorted(a.items()), sorted(b.items())
                        if [x for x, _ in a] != [x for x, _ in b]:
                            raise ValueError("稀疏词表不匹配")
                        a, b = [v for _, v in a], [v for _, v in b]
                    if not all(isclose(x, y, rel_tol=1e-5, abs_tol=1e-7) for x, y in zip(a, b, strict=True)):
                        raise ValueError("索引回读不一致")
                if row != target:
                    raise ValueError("索引元数据不匹配")
            if expected:
                raise ValueError("未召回完整索引")
        first = embeddings[0]
        for channel, query in (
            ("dense", list(first.values)),
            ("sparse", dict(first.sparse)),
            ("bm25", texts[0][:500]),
        ):
            if not fi.search(client, name, [state], channel, query, 3, timeout):
                raise ValueError(f"{channel} 未命中版本")


def clear(index, db, client, state):
    scope = index.scope(state)
    row = db.rag_demo_index_versions.find_one(scope)
    if row:
        for name in fi.collections(row["model"]):
            if client.has_collection(name):
                client.delete(name, filter=fi.predicate([state]), timeout=index.config.timeout_seconds)
        db.rag_demo_source_blocks.delete_many(scope)
        db.rag_demo_index_versions.delete_one(scope)
