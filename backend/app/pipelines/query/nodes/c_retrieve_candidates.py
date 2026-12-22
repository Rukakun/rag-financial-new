"""从预设范围内取得虚构样例证据。"""

from ..recall import retrieve
from ..plan import PlanState
from ..state import QueryState, QueryUpdate, demo_input, Evidence

SAMPLE_CORPUS = (
    Evidence("demo-doc", 1, "青禾银行发行绿色债券。"),
    Evidence("other-doc", 2, "另一份虚构报告提及绿色债券。"),
)


def recall(state: PlanState):
    """并行召回各独立列表。"""
    return {"lists": retrieve(state)}


def process(state: QueryState) -> QueryUpdate:
    """从预设范围内取得虚构样例证据。"""
    candidates = tuple(
        item for item in SAMPLE_CORPUS
        if item.document_id in state["allowed_document_ids"]
        and any("绿色债券" in query for query in state["queries"])
    )
    return {"candidates": candidates}


if __name__ == "__main__":
    print("模拟", process({**demo_input(), "queries": ("绿色债券",)})["candidates"])
