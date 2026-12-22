"""回读索引后以单条 MongoDB 记录发布当前文档。"""

from dataclasses import asdict
from math import isclose

from pymongo.errors import DuplicateKeyError, PyMongoError

from app.pipelines.ingest.document_metadata import TABLE_YEAR
from app.pipelines.ingest.state import IngestState, PublishedResult
from . import hybrid_milvus
from .txt_index import TxtIndex


class PublicationUncertain(RuntimeError):
    """发布写入结果未知，暂存数据需保留供核对。"""


class TxtPublication:
    """完整性核验及唯一发布记录。"""

    def __init__(self, index: TxtIndex):
        self.index = index

    def verify_indexes(self, state: IngestState) -> None:
        """回读 MongoDB 正文及 Milvus 向量，确认与暂存输入一致。"""
        index = self.index
        name = index.collection_name(state.task_id)
        timeout = index.config.timeout_seconds
        with index.mongo() as db, index.milvus() as vectors:
            rows = db.rag_demo_txt_chunks.find(index.scope(state)).sort("ordinal", 1)
            for actual, expected in zip(rows, index.chunk_rows(state), strict=True):
                if actual != expected:
                    raise ValueError("MongoDB 切片回读不一致")
            if state.embedding_model_id:
                self.verify_channels(vectors, state, name, timeout)
            for start in range(0, len(state.embeddings), 128):
                batch = state.embeddings[start:start + 128]
                ids = list(range(start + 1, start + len(batch) + 1))
                found = vectors.get(name, ids=ids, output_fields=["chunk_id", "vector"],
                                    timeout=timeout, consistency_level="Strong")
                by_id = {row["id"]: row for row in found}
                if by_id.keys() != set(ids) or len(found) != len(ids):
                    raise ValueError("Milvus 向量回读不完整")
                for ordinal, embedding in zip(ids, batch, strict=True):
                    row = by_id[ordinal]
                    values = row["vector"]
                    if (row["chunk_id"] != embedding.chunk_id or len(values) != len(embedding.values)
                            or any(not isclose(a, b, rel_tol=1e-6, abs_tol=1e-9)
                                   for a, b in zip(values, embedding.values, strict=True))):
                        raise ValueError("Milvus 向量与来源不一致")

    @staticmethod
    def verify_channels(vectors, state, name, timeout):
        """通过三路搜索分别核对返回键是否属于当前任务。"""
        keys = {index: item.chunk_id for index, item in enumerate(state.embeddings, 1)}
        item = state.embeddings[0]
        queries = {"dense": list(item.values), "sparse": dict(item.sparse), "bm25": state.search_texts[0].text}
        for channel, query in queries.items():
            hits = hybrid_milvus.search(vectors, name, channel, query, timeout)
            if not hits or any(keys.get(hit["id"]) != hit["entity"]["chunk_id"] for hit in hits):
                raise ValueError(f"{channel} 索引无法回查来源切片")

    @staticmethod
    def document_key(state: IngestState) -> dict[str, str]:
        """使用库和文档标识作为 MongoDB 唯一发布键。"""
        return {"kb": state.knowledge_base_id, "doc": state.document_id}

    def publish(self, state: IngestState, result: PublishedResult) -> None:
        """同库同文档只发布一次，发布结果不确定时不删除暂存。"""
        row = {
            "_id": self.document_key(state), **self.index.scope(state), "status": "READY",
            "filename": state.filename, "vector_collection": result.vector_collection,
            "embedding_model": state.embedding_model_id or self.index.config.environment["EMBEDDING_MODEL"],
            "index_kind": "bge_m3" if state.embedding_model_id else "legacy_dense",
            "embedding_dimensions": len(state.embeddings[0].values),
            "chunk_count": result.indexed_chunk_count, "relation_count": result.relation_count,
            "warnings": list(state.warnings), "graph_ready": state.graph_ready,
            "table_years": sorted({int(year) for chunk in state.chunks if chunk.page is not None
                                   for year in TABLE_YEAR.findall(chunk.text)}),
            **asdict(state.metadata),
        }
        try:
            with self.index.mongo() as db:
                db.rag_demo_txt_publications.insert_one(row)
                if db.rag_demo_txt_publications.find_one({"_id": row["_id"]}) != row:
                    raise PublicationUncertain("发布记录未能确认回读")
        except DuplicateKeyError:
            raise ValueError("此知识库中的文档已发布") from None
        except PyMongoError:
            raise PublicationUncertain("发布状态无法确认，保留该任务的暂存数据") from None

    def withdraw(self, state: IngestState) -> None:
        """验收模式先撤销本次发布，再由调用者清理暂存。"""
        with self.index.mongo() as db:
            result = db.rag_demo_txt_publications.delete_one({
                "_id": self.document_key(state), **self.index.scope(state),
            })
            if result.deleted_count != 1:
                raise PublicationUncertain("无法确认当前任务的发布记录已撤销")
