"""暂存真实切片和向量，或登记离线样例。"""

from dataclasses import replace

from app.repositories.txt_index import TxtIndex

from ..base import NodeBase
from ..state import Chunk, Embedding, IngestState, demo_state


class NodeStoreIndexes(NodeBase):
    """暂存真实切片和向量，或登记离线样例。"""

    name = "h_store_indexes"

    def __init__(self, index: TxtIndex | None = None):
        self.index = index

    def process(self, state: IngestState) -> IngestState:
        """确认切片和向量按标识一一对应，再登记切片标识。"""
        chunk_ids = tuple(chunk.chunk_id for chunk in state.chunks)
        embedding_ids = tuple(embedding.chunk_id for embedding in state.embeddings)
        if embedding_ids != chunk_ids or len(set(chunk_ids)) != len(chunk_ids):
            raise ValueError("切片与向量的标识未按顺序一一对应")
        if state.document_path is not None:
            search_ids = tuple(item.chunk_id for item in state.search_texts)
            if self.index is None or not chunk_ids or search_ids != chunk_ids:
                raise ValueError("暂存需要已配置的索引及一一对应的切片和检索文本")
            self.index.stage(state)
        return replace(state, indexed_chunk_ids=chunk_ids)


if __name__ == "__main__":
    state = replace(
        demo_state(),
        chunks=(Chunk("demo-doc-1", 1, "样例文本"),),
        embeddings=(Embedding("demo-doc-1", (4.0, 1.0)),),
    )
    print("模拟索引", NodeStoreIndexes()(state).indexed_chunk_ids)
