"""为固定样例句生成带来源的模拟关系。"""

from dataclasses import replace

from ..base import NodeBase
from ..state import Chunk, IngestState, Relation, demo_state


class NodeExtractRelations(NodeBase):
    """为固定样例句生成带来源的模拟关系。"""

    name = "i_extract_relations"

    def process(self, state: IngestState) -> IngestState:
        """识别虚构年报中的固定句子，将关系与来源切片绑定。"""
        relations = tuple(
            Relation("青禾银行", "发行", "绿色债券", chunk.chunk_id)
            for chunk in state.chunks
            if "青禾银行发行绿色债券。" in chunk.text
        )
        return replace(state, relations=relations)


if __name__ == "__main__":
    state = replace(
        demo_state(), chunks=(Chunk("demo-doc-1", 1, "青禾银行发行绿色债券。"),)
    )
    print("模拟关系", NodeExtractRelations()(state).relations)
