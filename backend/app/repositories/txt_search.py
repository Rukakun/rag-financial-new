"""从 READY 发布记录对应的任务集合检索原文。"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from app.adapters.bge_m3 import BgeEncoder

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
    page: int | None = None  # PDF 物理页
    section: str | None = None  # 完整章节路径
    asset_id: str | None = None  # 可回查原图
    chunk_type: str = "text"  # 证据类型
    table_id: str = ""  # 父表键
    parent_chunk_id: str = ""  # 父切片键
    row_count: int = 0  # 表内数据行数
    row_index: int = 0  # 行号
    quality: str = ""  # 表格质量
    context: str = ""  # 题注和表头
    source_path: str = ""  # JSON 回查路径
    subject: str = ""  # 内容主体
    report_year: int | None = None  # 已确认的报告期
    version_id: str = ""  # 可见发布版本


class TxtSearch:
    """绑定任务、文档和库查询向量及正文。"""

    def __init__(self, index: TxtIndex):
        self.index = index

    def search(self, scope: Mapping[str, frozenset[str] | None], vector: tuple[float, ...],
               *, require_access: Callable[[], None] | None = None, question: str | None = None) -> tuple[TxtEvidence, ...]:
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
        bge_vector = None
        with self.index.mongo() as db, self.index.milvus() as vectors:
            for row in db.rag_demo_txt_publications.find({"status": "READY", "$or": clauses}):
                encoded, model_id = vector, self.index.config.environment.get("EMBEDDING_MODEL")
                if row.get("index_kind") in ("bge_m3","financial_v2"):
                    if bge_vector is None:
                        encoder = BgeEncoder.configured(self.index.config)
                        if encoder is None or question is None:
                            raise ValueError("索引需要当前 BGE-M3 编码配置")
                        if require_access is not None:
                            require_access()
                        [(dense, _)] = encoder.encode([question])
                        bge_vector = dense, encoder.model_id
                    encoded, model_id = bge_vector
                elif callable(encoded):
                    encoded=encoded()
                top.extend(self._search_document(db, vectors, row, encoded, model_id, require_access))
                top.sort(key=lambda hit: hit[0], reverse=True)
                del top[5:]
        return tuple(item for _, item in top)

    def search_question(self, scope, vector, question, require_access):
        return self.search(scope, vector, question=question, require_access=require_access)

    def _search_document(self, db, vectors, row, vector, model_id, require_access):
        """核对编码配置和索引归属，再将命中映射到原文。"""
        if row.get("index_kind")=="financial_v2":
            from .query_sources import Publication
            from .financial_search import direct
            from .financial_index import collections,search
            publication=Publication(**{k:row[k] for k in Publication.__dataclass_fields__ if k in row})
            if (row["vector_collection"]!=collections(model_id)[0] or row["embedding_model"]!=model_id
                    or row["embedding_dimensions"]!=len(vector)):
                raise ValueError("发布索引不兼容")
            if require_access:
                require_access()
            matches=search(vectors,row["vector_collection"],[publication],"dense",list(vector),5,
                           self.index.config.timeout_seconds)
            if require_access:
                require_access()
            for hit in matches:
                yield hit["distance"],direct(hit["entity"],hit["distance"]).locator
            return
        collection = self.index.collection_name(row["task_id"])
        if (collection != row["vector_collection"] or row["embedding_dimensions"] != len(vector)
                or row["embedding_model"] != model_id):
            raise ValueError("发布索引与当前编码配置不匹配")
        if require_access is not None:
            require_access()
        [hits] = vectors.search(
            collection, data=[list(vector)], anns_field="vector", limit=5, output_fields=["chunk_id"],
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
            yield hit["distance"], TxtEvidence(**{key: item[key] for key in TxtEvidence.__dataclass_fields__ if key in item})
