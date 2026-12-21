"""核验模拟索引和关系来源并返回摘要。"""

from dataclasses import replace

from ..base import NodeBase
from ..state import IngestState, Relation, SimulatedResult, demo_state


class NodeVerifyAndPublish(NodeBase):
    """核验模拟索引和关系来源并返回摘要。"""

    name = "j_verify_and_publish"

    def process(self, state: IngestState) -> IngestState:
        """确认至少登记一个切片，且每条关系的来源都已登记。"""
        indexed_ids = set(state.indexed_chunk_ids)
        if not indexed_ids:
            raise ValueError("至少需要一个已登记的切片")
        if any(relation.chunk_id not in indexed_ids for relation in state.relations):
            raise ValueError("关系来源未登记到模拟索引")
        result = SimulatedResult(len(indexed_ids), len(state.relations))
        return replace(state, simulated_result=result)


if __name__ == "__main__":
    state = replace(
        demo_state(),
        indexed_chunk_ids=("demo-doc-1",),
        relations=(Relation("青禾银行", "发行", "绿色债券", "demo-doc-1"),),
    )
    print("模拟发布摘要", NodeVerifyAndPublish()(state).simulated_result)
