"""为样例图注附加固定的模拟说明。"""

from dataclasses import replace

from ..base import NodeBase
from ..state import ContentBlock, FigureDescription, IngestState, demo_state


class NodeDescribeFigures(NodeBase):
    """为样例图注附加固定的模拟说明。"""

    name = "d_describe_figures"

    def process(self, state: IngestState) -> IngestState:
        """将以「图：」开头的段落视为样例图注，并保留段落位置。"""
        if state.document_path is not None:
            if state.capture_figures is None:
                return replace(state, figure_descriptions=())
            descriptions, warnings = state.capture_figures()
            return replace(state, figure_descriptions=descriptions, warnings=(*state.warnings, *warnings))
        figure_descriptions = tuple(
            FigureDescription(block.paragraph, "模拟图表说明，原图注：" + block.text)
            for block in state.cleaned_blocks
            if block.text.startswith("图：")
        )
        return replace(state, figure_descriptions=figure_descriptions)


if __name__ == "__main__":
    state = replace(demo_state(), cleaned_blocks=(ContentBlock(2, "图：收入构成"),))
    print("模拟图表说明", NodeDescribeFigures()(state).figure_descriptions)
