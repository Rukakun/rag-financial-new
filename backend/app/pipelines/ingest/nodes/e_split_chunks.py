"""把每个清洗后的样例段落转成一个切片。"""

from dataclasses import replace

from ..base import NodeBase
from ..state import Chunk, ContentBlock, IngestState, demo_state


class NodeSplitChunks(NodeBase):
    """把每个清洗后的样例段落转成一个切片。"""

    name = "e_split_chunks"

    def process(self, state: IngestState) -> IngestState:
        """按文档和段落编号生成可回查的切片标识。"""
        chunks = tuple(
            Chunk(f"{state.document_id}-{block.paragraph}", block.paragraph, block.text)
            for block in state.cleaned_blocks
        )
        return replace(state, chunks=chunks)


if __name__ == "__main__":
    state = replace(
        demo_state(), cleaned_blocks=(ContentBlock(1, "青禾银行发行绿色债券。"),)
    )
    print("模拟切片", NodeSplitChunks()(state).chunks)
