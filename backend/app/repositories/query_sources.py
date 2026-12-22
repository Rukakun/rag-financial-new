"""在授权发布集合内搜索，并按任务、库、文档和切片回查原文。"""

from dataclasses import dataclass
from urllib.parse import quote

from . import hybrid_milvus
from .txt_search import TxtEvidence


@dataclass(frozen=True)
class Publication:
    knowledge_base_id: str  # 库
    document_id: str  # 文档
    task_id: str  # 发布任务
    vector_collection: str  # 独立索引
    embedding_model: str  # 编码版本
    embedding_dimensions: int  # 向量维度
    graph_ready: bool = False  # 可用关系
    index_kind: str = "legacy_dense"  # 索引格式

    def scope(self):
        return {"task_id": self.task_id, "knowledge_base_id": self.knowledge_base_id,
                "document_id": self.document_id}


@dataclass(frozen=True)
class Edge:
    subject: str  # 主体
    predicate: str  # 关系
    object_name: str  # 客体
    key: str  # 原文键
    quote: str  # 逐字证据


@dataclass(frozen=True)
class Hit:
    key: str  # 本地复合键或规范网址
    text: str  # 原文或网页摘要
    score: float  # 单路分数
    locator: TxtEvidence | None = None  # 本地定位
    ordinal: int = 0  # 文档内顺序
    path: tuple[Edge, ...] = ()  # 图谱来源
    url: str | None = None  # 网页地址
    title: str = ""  # 网页标题
    published_at: str | None = None  # 网页日期
    rank: int = 0  # 单路位置


def publications(index, scope, years):
    """在授权文档内匹配报告期和表格披露的对比年度。"""
    clauses = [{"knowledge_base_id": kb, "document_id": {"$in": list(ids)}}
               for kb, ids in scope.document_ids.items() if ids]
    if not clauses:
        return []
    with index.mongo() as db:
        rows = db.rag_demo_txt_publications.find({"status": "READY", "$or": clauses})
        return [Publication(**{k: row[k] for k in Publication.__dataclass_fields__ if k in row})
                for row in rows if not years or not row.get("year") or row["year"] in years
                or not set(years).isdisjoint(row.get("table_years", ()))]


def local_hit(item, score):
    source = TxtEvidence(**{k: item[k] for k in TxtEvidence.__dataclass_fields__ if k in item})
    key = "/".join(quote(item[k], safe="") for k in ("knowledge_base_id", "document_id", "chunk_id"))
    return Hit(key, source.text, score, source, item["ordinal"])


def vector_hits(services, rows, channel, encoded, limit):
    """编码只匹配同版本的发布，独立索引在查询前已按文档过滤。"""
    if not rows:
        return []
    index = services.index
    hits = []
    from .financial_search import hits as shared_hits
    shared=[r for r in rows if r.index_kind=="financial_v2"]
    if shared:
        hits.extend(shared_hits(services,shared,channel,encoded,limit))
        rows=[r for r in rows if r.index_kind!="financial_v2"]
        if not rows:
            return sorted(hits,key=lambda hit:(-hit.score,hit.key))[:limit]
    services.check()
    with index.mongo() as db, index.milvus() as vectors:
        for row in rows:
            name = index.collection_name(row.task_id)
            if name != row.vector_collection:
                raise ValueError("发布索引归属错误")
            if channel == "bm25":
                query = encoded
            else:
                model, dense, sparse = encoded[row.index_kind]
                if row.embedding_model != model or row.embedding_dimensions != len(dense):
                    raise ValueError("编码版本或维度错误")
                query = list(dense) if channel == "dense" else dict(sparse)
            services.check()
            found = hybrid_milvus.search(vectors, name, channel, query, index.config.timeout_seconds, limit)
            services.check()
            items = db.rag_demo_txt_chunks.find({**row.scope(), "ordinal": {"$in": [h["id"] for h in found]}})
            by_id = {item["ordinal"]: item for item in items}
            for result in found:
                item = by_id[result["id"]]
                if item["chunk_id"] != result["entity"]["chunk_id"]:
                    raise ValueError("切片键不符")
                hits.append(local_hit(item, result["distance"]))
    return sorted(hits, key=lambda hit: (-hit.score, hit.key))[:limit]
