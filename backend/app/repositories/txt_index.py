"""将入库切片及其向量写入当前任务的暂存区。"""

from contextlib import contextmanager
from dataclasses import asdict
from uuid import UUID

from pymilvus import MilvusClient
from pymongo import MongoClient
from pymongo.write_concern import WriteConcern

from app.config import DemoConfig
from app.pipelines.ingest.state import IngestState
from . import hybrid_milvus


class TxtIndex:
    """用独立向量集合隔离任务，MongoDB 记录回查键和正文。"""

    def __init__(self, config: DemoConfig):
        self.config = config
        env = config.environment
        for name in ("MONGO_URL", "MONGO_DB_NAME", "MILVUS_URL", "EMBEDDING_MODEL"):
            if not env.get(name):
                raise ValueError(f"入库配置缺失（{name}）")

    @staticmethod
    def collection_name(task_id: str) -> str:
        """限制集合名来源为标准任务 UUID。"""
        return f"rag_demo_txt_{UUID(task_id).hex}"

    @contextmanager
    def mongo(self):
        """使用多数写入确认，连接仅在当前操作期间保留。"""
        env = self.config.environment
        with MongoClient(env["MONGO_URL"], timeoutMS=int(self.config.timeout_seconds * 1000)) as client:
            yield client.get_database(env["MONGO_DB_NAME"], write_concern=WriteConcern(w="majority"))

    @contextmanager
    def milvus(self):
        """按配置连接向量服务。"""
        env = self.config.environment
        client = MilvusClient(uri=env["MILVUS_URL"], token=env.get("MILVUS_TOKEN") or "",
                              timeout=self.config.timeout_seconds)
        try:
            yield client
        finally:
            client.close()

    @staticmethod
    def scope(state: IngestState) -> dict[str, str]:
        """暂存数据同时绑定任务、知识库和文档。"""
        return {"task_id": state.task_id, "knowledge_base_id": state.knowledge_base_id,
                "document_id": state.document_id}

    def chunk_rows(self, state: IngestState):
        """持久化原文切片、来源和检索文本，序号对应向量主键。"""
        for position, (chunk, search) in enumerate(zip(state.chunks, state.search_texts, strict=True), 1):
            yield {
                "_id": f"{state.task_id}:{position}", **self.scope(state),
                **asdict(chunk), "ordinal": position, "filename": state.filename,
                "search_text": search.text,
            }

    def stage(self, state: IngestState) -> None:
        """写入 MongoDB 和独立 Milvus 集合，等待 J 核验后发布。"""
        name = self.collection_name(state.task_id)
        timeout = self.config.timeout_seconds
        with self.mongo() as db, self.milvus() as vectors:
            dim = len(state.embeddings[0].values)
            if state.embedding_model_id:
                hybrid_milvus.create(vectors, name, dim, timeout)
            else:
                vectors.create_collection(name, dimension=dim, consistency_level="Strong", timeout=timeout)
            rows = self.chunk_rows(state)
            for start in range(0, len(state.embeddings), 128):
                if state.require_ingest_access:
                    state.require_ingest_access()
                batch = state.embeddings[start:start + 128]
                records = [next(rows) for _ in batch]
                db.rag_demo_txt_chunks.insert_many(records)
                if state.require_ingest_access:
                    state.require_ingest_access()
                vectors.insert(name, [self.vector_row(row, embedding)
                                      for row, embedding in zip(records, batch, strict=True)], timeout=timeout)

    @staticmethod
    def vector_row(row, embedding):
        item = {"id": row["ordinal"], "chunk_id": embedding.chunk_id, "vector": list(embedding.values)}
        if embedding.sparse:
            item.update(learned_sparse=dict(embedding.sparse), bm25_text=hybrid_milvus.lexemes(row["search_text"]))
        return item

    def drop_staging(self, state: IngestState) -> None:
        """清理当前任务的向量和切片，两边均尝试清理。"""
        try:
            with self.milvus() as vectors:
                name = self.collection_name(state.task_id)
                if vectors.has_collection(name, timeout=self.config.timeout_seconds):
                    vectors.drop_collection(name, timeout=self.config.timeout_seconds)
        finally:
            with self.mongo() as db:
                db.rag_demo_txt_chunks.delete_many(self.scope(state))
