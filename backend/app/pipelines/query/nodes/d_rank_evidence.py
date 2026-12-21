"""按样例候选顺序去重并选取证据。"""

from ..state import QueryState, QueryUpdate, demo_input, Evidence


def process(state: QueryState) -> QueryUpdate:
    """按样例候选顺序去重并选取证据。"""
    unique: dict[tuple[str, int], Evidence] = {}
    for candidate in state["candidates"]:
        unique.setdefault((candidate.document_id, candidate.paragraph), candidate)
    ranked = tuple(unique.values())
    return {"ranked": ranked, "evidence": ranked[:2]}


if __name__ == "__main__":
    print("模拟", process({**demo_input(), "candidates": (Evidence("demo-doc", 1, "青禾银行发行绿色债券。"),)})["ranked"])
