"""从 READY 发布记录对应的任务集合检索原文。"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from .txt_index import TxtIndex


@dataclass(frozen=True)
class TxtEvidence:
    """绑定可回查定位的原文。"""

    knowledge_base_id: str  # 所属库
    document_id: str  # 来源文档
    chunk_id: str  # 来源切片
    filename: str  # 显示名称
    paragraph: int  # 段落号
    start_line: int  # 起始行
    end_line: int  # 结束行
    text: str  # 原文


class TxtSearch:
    """绑定任务、文档和库查询向量及正文。"""

    def __init__(self, index: TxtIndex):
        self.index = index

    def search(self, scope: Mapping[str, frozenset[str] | None], vector: tuple[float, ...],
               *, require_access: Callable[[], None] | None = None) -> tuple[TxtEvidence, ...]:
        """空范围不访问索引，None 仅供本机 CLI 选中整库。"""
        clauses = [
            {"knowledge_base_id": kb, **({"document_id": {"$in": sorted(docs)}} if docs is not None else {})}
            for kb, docs in scope.items() if docs is None or docs
        ]
        if not clauses:
            return ()
        if require_access is not None:
            require_access()
        top = []
        with self.index.mongo() as db, self.index.milvus() as vectors:
            for row in db.rag_demo_txt_publications.find({"status": "READY", "$or": clauses}):
                top.extend(self._search_document(db, vectors, row, vector, require_access))
                top.sort(key=lambda hit: hit[0], reverse=True)
                del top[5:]
        return tuple(item for _, item in top)

    def _search_document(self, db, vectors, row, vector, require_access):
        """核对编码配置和索引归属，再将命中映射到原文。"""
        collection = self.index.collection_name(row["task_id"])
        if (collection != row["vector_collection"] or row["embedding_dimensions"] != len(vector)
                or row["embedding_model"] != self.index.config.environment["EMBEDDING_MODEL"]):
            raise ValueError("发布索引与当前编码配置不匹配")
        if require_access is not None:
            require_access()
        [hits] = vectors.search(
            collection, data=[list(vector)], limit=5, output_fields=["chunk_id"],
            consistency_level="Strong", search_params={"metric_type": "COSINE"},
            timeout=self.index.config.timeout_seconds,
        )
        scope = {key: row[key] for key in ("knowledge_base_id", "document_id", "task_id")}
        if require_access is not None:
            require_access()
        found = db.rag_demo_txt_chunks.find({**scope, "ordinal": {"$in": [hit["id"] for hit in hits]}})
        by_ordinal = {item["ordinal"]: item for item in found}
        for hit in hits:
            item = by_ordinal[hit["id"]]
            if item["chunk_id"] != hit["entity"]["chunk_id"]:
                raise ValueError("切片与发布索引不一致")
            yield hit["distance"], TxtEvidence(**{key: item[key] for key in TxtEvidence.__dataclass_fields__})
