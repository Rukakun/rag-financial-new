"""两个共享三路集合。每一次读写均绑定库、文档及版本。"""

import json
from hashlib import sha256

from pymilvus import DataType, Function, FunctionType

from .hybrid_milvus import METRICS

CHUNKS = "financial_chunks_v2"
SUBJECTS = "financial_subjects_v2"
FIELDS = {"dense": "dense_vector", "sparse": "sparse_vector", "bm25": "bm25_sparse"}
COMMON = (
    "kb_id document_id version_id model_id filename subject_name aliases subject_type "
    "ticker company document_type search_text"
).split()
DETAIL = (
    "chunk_id title parent_title section_path source_path chunk_type parent_chunk_id "
    "table_id content content_hash asset_id quality context"
).split()
NUMBERS = "chunk_index paragraph start_line end_line page row_index row_count".split()


def collections(model):
    suffix = "" if model == "BAAI/bge-m3" else "_" + sha256(model.encode()).hexdigest()[:12]
    return CHUNKS + suffix, SUBJECTS + suffix


def ensure(vectors, name, timeout):
    if vectors.has_collection(name, timeout=timeout):
        vectors.load_collection(name, timeout=timeout)
        return
    schema = vectors.create_schema(auto_id=False, enable_dynamic_field=False)
    schema.add_field("id", DataType.VARCHAR, max_length=64, is_primary=True)
    details = name.startswith(CHUNKS)
    for field in COMMON + (DETAIL if details else []):
        if field == "search_text":
            schema.add_field(
                field,
                DataType.VARCHAR,
                max_length=65535,
                enable_analyzer=True,
                analyzer_params={"tokenizer": "jieba", "filter": ["lowercase"]},
            )
        else:
            schema.add_field(field, DataType.VARCHAR, max_length=16384)
    for field in ["year"] + (NUMBERS if details else []):
        schema.add_field(field, DataType.INT64)
    schema.add_field("dense_vector", DataType.FLOAT_VECTOR, dim=1024)
    schema.add_field("sparse_vector", DataType.SPARSE_FLOAT_VECTOR)
    schema.add_field("bm25_sparse", DataType.SPARSE_FLOAT_VECTOR)
    schema.add_function(
        Function(
            name="full_text",
            function_type=FunctionType.BM25,
            input_field_names=["search_text"],
            output_field_names=["bm25_sparse"],
        )
    )
    indexes = vectors.prepare_index_params()
    for channel, field in FIELDS.items():
        indexes.add_index(
            field_name=field,
            index_type="AUTOINDEX" if channel == "dense" else "SPARSE_INVERTED_INDEX",
            metric_type=METRICS[channel],
        )
    for field in ("kb_id", "document_id", "version_id"):
        indexes.add_index(field_name=field, index_type="INVERTED")
    vectors.create_collection(name, schema=schema, index_params=indexes, consistency_level="Strong", timeout=timeout)


def identity(row):
    return row.knowledge_base_id, row.document_id, row.task_id


def predicate(rows):
    if not rows:
        raise ValueError("禁止空范围查询")
    return " or ".join(
        "(kb_id == %s and document_id == %s and version_id == %s)"
        % tuple(json.dumps(value, ensure_ascii=False) for value in identity(row))
        for row in rows
    )


def search(client, name, rows, channel, query, limit, timeout, tables=False):
    subjects = name.startswith(SUBJECTS)
    where = f"({predicate(rows)})"
    if tables:
        where += ' and chunk_type == "table"'
    outputs = ["kb_id", "document_id", "version_id", "model_id", "year", "filename", "subject_name", "company"]
    outputs += (
        ["aliases", "ticker", "subject_type"]
        if subjects
        else [
            "chunk_id",
            "section_path",
            "source_path",
            "chunk_type",
            "parent_chunk_id",
            "table_id",
            "content",
            "asset_id",
            "quality",
            "context",
            *NUMBERS,
        ]
    )
    [hits] = client.search(
        name,
        data=[query],
        anns_field=FIELDS[channel],
        limit=limit,
        filter=where,
        output_fields=outputs,
        consistency_level="Strong",
        timeout=timeout,
        search_params={"metric_type": METRICS[channel]},
    )
    allowed = {identity(row) for row in rows}
    for hit in hits:
        item = hit["entity"]
        if (item["kb_id"], item["document_id"], item["version_id"]) not in allowed:
            raise ValueError("索引来源越界")
        if name not in collections(item["model_id"]):
            raise ValueError("索引模型不一致")
    return hits


def record(state, vector, text, ordinal=None):
    meta = state.metadata
    key = f"{state.task_id}:{vector.chunk_id}"
    data = dict(
        id=sha256(key.encode()).hexdigest(),
        kb_id=state.knowledge_base_id,
        document_id=state.document_id,
        version_id=state.task_id,
        model_id=state.embedding_model_id,
        filename=state.filename,
        subject_name=meta.company,
        aliases="|".join(meta.aliases),
        subject_type="document",
        ticker=meta.ticker,
        company=meta.company,
        year=meta.year or 0,
        document_type=meta.document_type,
        search_text=text[:16000],
        dense_vector=list(vector.values),
        sparse_vector=dict(vector.sparse),
    )
    if ordinal is None:
        if vector.chunk_id != "document":
            data.update(subject_name=vector.chunk_id, subject_type="content", aliases="", ticker="")
        return data
    chunk = state.chunks[ordinal - 1]
    section = (chunk.section or "")[:4000]
    titles = section.split("/")
    data.update(
        chunk_id=chunk.chunk_id,
        chunk_index=ordinal,
        title=titles[-1],
        parent_title=titles[-2] if len(titles) > 1 else "",
        section_path=section,
        subject_name=chunk.subject or meta.company,
        subject_type="content" if chunk.subject else "document",
        year=chunk.report_year or 0,
        content=chunk.text,
        content_hash=sha256(chunk.text.encode()).hexdigest(),
        asset_id=chunk.asset_id or "",
        page=chunk.page or 0,
    )
    for k in (
        "paragraph",
        "start_line",
        "end_line",
        "source_path",
        "chunk_type",
        "table_id",
        "parent_chunk_id",
        "row_index",
        "row_count",
        "quality",
        "context",
    ):
        data[k] = getattr(chunk, k)
    return data
