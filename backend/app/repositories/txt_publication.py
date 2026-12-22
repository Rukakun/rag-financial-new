"""回读索引后以单条 MongoDB 记录发布当前文档。"""

from dataclasses import asdict

from pymongo.errors import DuplicateKeyError, PyMongoError

from app.pipelines.ingest.document_metadata import TABLE_YEAR, YEAR
from app.pipelines.ingest.state import IngestState, PublishedResult
from . import financial_stage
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
        with index.mongo() as db, index.milvus() as vectors:
            financial_stage.verify(db, vectors, index, state, index.config.timeout_seconds)

    @staticmethod
    def document_key(state: IngestState) -> dict[str, str]:
        """使用库和文档标识作为 MongoDB 唯一发布键。"""
        return {"kb": state.knowledge_base_id, "doc": state.document_id}

    def publish(self, state: IngestState, result: PublishedResult) -> None:
        """同库同文档只发布一次，发布结果不确定时不删除暂存。"""
        row = {
            "_id": self.document_key(state),
            **self.index.scope(state),
            "status": "READY",
            "filename": state.filename,
            "vector_collection": result.vector_collection,
            "embedding_model": state.embedding_model_id,
            "index_kind": "financial_v2",
            "embedding_dimensions": len(state.embeddings[0].values),
            "chunk_count": result.indexed_chunk_count,
            "relation_count": result.relation_count,
            "warnings": list(state.warnings),
            "graph_ready": state.graph_ready,
            "table_years": sorted(
                {
                    int(year)
                    for chunk in state.chunks
                    if chunk.page is not None
                    for year in TABLE_YEAR.findall(chunk.text)
                }
                | {
                    int(year)
                    for block in state.blocks
                    if block.table
                    for cell in block.table.header
                    for year in YEAR.findall(cell)
                }
                | {chunk.report_year for chunk in state.chunks if chunk.report_year}
            ),
            **asdict(state.metadata),
            "aliases": list(state.metadata.aliases),
            "metadata_sources": list(state.metadata.metadata_sources),
        }
        try:
            with self.index.mongo() as db:
                if state.replaces:
                    current = {"_id": row["_id"], "task_id": state.replaces, "status": "READY"}
                    old = db.rag_demo_txt_publications.find_one(current)
                    if not old:
                        raise ValueError("当前版本已改变")
                    db.rag_demo_publication_history.replace_one(
                        {"_id": state.replaces}, {"_id": state.replaces, "publication": old}, upsert=True
                    )
                    if not db.rag_demo_txt_publications.replace_one(current, row).matched_count:
                        raise ValueError("发布版本冲突")
                else:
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
            result = db.rag_demo_txt_publications.delete_one(
                {
                    "_id": self.document_key(state),
                    **self.index.scope(state),
                }
            )
            if result.deleted_count != 1:
                raise PublicationUncertain("无法确认当前任务的发布记录已撤销")
