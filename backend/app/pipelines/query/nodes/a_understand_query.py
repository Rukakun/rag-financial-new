"""按固定规则识别问候语。"""

from ..state import QueryState, QueryUpdate, demo_input, Intent


def process(state: QueryState) -> QueryUpdate:
    """按固定规则识别问候语。"""
    intent: Intent = (
        "CHAT" if state["question"].strip(" ！!。") in {"你好", "您好"} else "KNOWLEDGE"
    )
    return {"intent": intent}


if __name__ == "__main__":
    print("模拟", process(demo_input("你好"))["intent"])
