"""清理样例段落首尾的空白。"""

from dataclasses import replace

from ..base import NodeBase
from ..state import ContentBlock, IngestState, demo_state


class NodeCleanContent(NodeBase):
    """清理样例段落首尾的空白。"""

    name = "c_clean_content"

    def process(self, state: IngestState) -> IngestState:
        """保留段落位置和正文中的数字、符号及单位。"""
        cleaned_blocks = tuple(
            replace(block, text=block.text.strip()) for block in state.blocks
        )
        return replace(state, cleaned_blocks=cleaned_blocks)


if __name__ == "__main__":
    state = replace(demo_state(), blocks=(ContentBlock(1, "  同比增长 5%。  "),))
    print("模拟清洗", NodeCleanContent()(state).cleaned_blocks)
