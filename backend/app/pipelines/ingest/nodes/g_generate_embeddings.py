"""生成可复现的占位向量。"""

from dataclasses import replace

from ..base import NodeBase
from ..state import Embedding, IngestState, SearchText, demo_state


class NodeGenerateEmbeddings(NodeBase):
    """生成可复现的占位向量。"""

    name = "g_generate_embeddings"

    def process(self, state: IngestState) -> IngestState:
        """取检索文本的字符数和行数作为两个模拟维度。"""
        embeddings = tuple(
            Embedding(item.chunk_id, (float(len(item.text)), float(len(item.text.splitlines()))))
            for item in state.search_texts
        )
        return replace(state, embeddings=embeddings)


if __name__ == "__main__":
    state = replace(demo_state(), search_texts=(SearchText("demo-doc-1", "样例文本"),))
    print("模拟向量", NodeGenerateEmbeddings()(state).embeddings)
