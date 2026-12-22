"""清理段落首尾空白，保留财务原文。"""

from dataclasses import replace

from ..base import NodeBase
from ..state import ContentBlock, IngestState, demo_state


class NodeCleanContent(NodeBase):
    """清理段落首尾空白，保留财务原文。"""

    name = "c_clean_content"

    def process(self, state: IngestState) -> IngestState:
        """保留段落位置和正文中的数字、符号及单位。"""
        if state.document_path is not None and any(
            block.start_line is None or block.end_line is None for block in state.blocks
        ):
            raise ValueError("TXT 清洗需要完整的原文行范围")
        cleaned_blocks = tuple(
            block if block.table else replace(block, text=block.text.strip()) for block in state.blocks if block.text.strip()
        )
        return replace(state, cleaned_blocks=cleaned_blocks)


if __name__ == "__main__":
    state = replace(demo_state(), blocks=(ContentBlock(1, "  同比增长 5%。  "),))
    print("模拟清洗", NodeCleanContent()(state).cleaned_blocks)
