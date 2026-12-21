"""检查样例文档的标识和输入文本。"""

from dataclasses import replace

from ..base import NodeBase
from ..state import IngestState, demo_state


class NodeValidateDocument(NodeBase):
    """检查样例文档的标识和输入文本。"""

    name = "a_validate_document"

    def process(self, state: IngestState) -> IngestState:
        """检查任务、知识库、文档、文件名和正文均已提供。"""
        required_inputs = (
            state.task_id,
            state.knowledge_base_id,
            state.document_id,
            state.filename,
            state.sample_text,
        )
        if any(not value.strip() for value in required_inputs):
            raise ValueError("样例文档的标识、文件名和正文均不能为空")
        return replace(state, validated=True)


if __name__ == "__main__":
    state = demo_state()
    print("模拟校验", NodeValidateDocument()(state).validated)
