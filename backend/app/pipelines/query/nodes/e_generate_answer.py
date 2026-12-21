"""根据意图和证据生成固定格式的模拟回答。"""

from ..state import QueryState, QueryUpdate, demo_input


def process(state: QueryState) -> QueryUpdate:
    """根据意图和证据生成固定格式的模拟回答。"""
    evidence = state.get("evidence", ())
    if state["intent"] == "CHAT":
        return {"answer": "模拟回答：你好！", "citations": ()}
    if not evidence:
        return {"answer": "模拟回答：样例范围内没有可引用的证据。", "citations": ()}
    answer = "模拟回答：" + " ".join(
        f"[{number}] {item.text}" for number, item in enumerate(evidence, start=1)
    )
    return {"answer": answer, "citations": evidence}


if __name__ == "__main__":
    print("模拟", process({**demo_input("你好"), "intent": "CHAT"})["answer"])
