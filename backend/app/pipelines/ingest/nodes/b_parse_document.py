"""将虚构年报按非空行组织为段落。"""

from dataclasses import replace

from ..base import NodeBase
from ..state import ContentBlock, IngestState, demo_state


class NodeParseDocument(NodeBase):
    """将虚构年报按非空行组织为段落。"""

    name = "b_parse_document"

    def process(self, state: IngestState) -> IngestState:
        """按阅读顺序生成带段落编号的内容块。"""
        paragraphs = [line for line in state.sample_text.splitlines() if line.strip()]
        blocks = tuple(
            ContentBlock(paragraph=position, text=line)
            for position, line in enumerate(paragraphs, start=1)
        )
        return replace(state, blocks=blocks)


if __name__ == "__main__":
    state = demo_state()
    print("模拟解析", NodeParseDocument()(state).blocks)
