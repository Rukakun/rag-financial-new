"""建立保留原问题的模拟查询计划。"""

from ..state import QueryState, QueryUpdate, demo_input


def process(state: QueryState) -> QueryUpdate:
    """建立保留原问题的模拟查询计划。"""
    return {"queries": (state["question"],)}


if __name__ == "__main__":
    print("模拟", process(demo_input())["queries"])
