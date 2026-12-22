"""仅在可见发布版内匹配主体及切片，直接从 Milvus 返回原文。"""

from collections import defaultdict

from . import financial_index as fi
from .query_sources import local_hit


def groups(rows):
    result = defaultdict(list)
    for row in rows:
        if row.index_kind != "financial_v2":
            continue
        if row.vector_collection != fi.collections(row.embedding_model)[0] or row.embedding_dimensions != 1024:
            raise ValueError("发布模型归属错误")
        result[row.embedding_model].append(row)
    return result


def direct(item, score):
    return local_hit(
        dict(
            item,
            knowledge_base_id=item["kb_id"],
            text=item["content"],
            ordinal=item["chunk_index"],
            section=item["section_path"] or None,
            page=item["page"] or None,
            asset_id=item["asset_id"] or None,
            subject=item["subject_name"],
            report_year=item["year"] or None,
        ),
        score,
    )


def query_vectors(encoded, channel, model):
    if channel == "bm25":
        return encoded
    name, dense, sparse = encoded["bge_m3"]
    if model != name:
        raise ValueError("当前模型与索引不兼容")
    return list(dense) if channel == "dense" else dict(sparse)


def hits(services, rows, channel, encoded, limit, tables=False):
    index = services.index
    with index.milvus() as client:
        for model, group in groups(rows).items():
            services.check()
            query = query_vectors(encoded, channel, model)
            results = fi.search(
                client, group[0].vector_collection, group, channel, query, limit, index.config.timeout_seconds, tables
            )
            services.check()
            for result in results:
                yield direct(result["entity"], result["distance"])


def subjects(services, rows, channel, encoded, question):
    """只将原问题中确有的名称、代码、别名作为优先文档，不排除同名或对比主体。"""
    index = services.index
    preferred = set()
    services.check()
    with index.milvus() as client:
        for model, group in groups(rows).items():
            query = query_vectors(encoded, channel, model)
            matches = fi.search(
                client, fi.collections(model)[1], group, channel, query, 100, index.config.timeout_seconds
            )
            services.check()
            for match in matches:
                row = match["entity"]
                terms = [row["subject_name"], row["ticker"], *row["aliases"].split("|")]
                if any(len(t) >= 2 and t.casefold() in question.casefold() for t in terms):
                    preferred.add(row["version_id"])
    return [r for r in rows if r.task_id in preferred]
