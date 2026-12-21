"""在内存中模拟索引登记。"""

from dataclasses import replace

from ..base import NodeBase
from ..state import Chunk, Embedding, IngestState, demo_state


class NodeStoreIndexes(NodeBase):
    """在内存中模拟索引登记。"""

    name = "h_store_indexes"

    def process(self, state: IngestState) -> IngestState:
        """确认切片和向量按标识一一对应，再登记切片标识。"""
        chunk_ids = tuple(chunk.chunk_id for chunk in state.chunks)
        embedding_ids = tuple(embedding.chunk_id for embedding in state.embeddings)
        if embedding_ids != chunk_ids or len(set(chunk_ids)) != len(chunk_ids):
            raise ValueError("切片与向量的标识未按顺序一一对应")
        return replace(state, indexed_chunk_ids=chunk_ids)


if __name__ == "__main__":
    state = replace(
        demo_state(),
        chunks=(Chunk("demo-doc-1", 1, "样例文本"),),
        embeddings=(Embedding("demo-doc-1", (4.0, 1.0)),),
    )
    print("模拟索引", NodeStoreIndexes()(state).indexed_chunk_ids)
