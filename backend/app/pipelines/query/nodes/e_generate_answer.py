"""根据意图和证据生成固定格式的模拟回答。"""

from ..live_state import LiveState
from ..txt_answer import TxtAnswer, select_answer
from ..state import QueryState, QueryUpdate, demo_input


def answer(state: LiveState):
    """只将排序选中的真实本地原文交给选证模型。"""
    plan, services = state["understanding"], state["services"]
    if plan.intent == "CHAT":
        return {"answer": TxtAnswer("你好，请问想查阅哪些金融资料？")}
    if plan.clarify:
        return {"answer": TxtAnswer("请补充需要查询的主体、年份或指标。")}
    evidence = tuple(hit.locator for hit in state["selected"] if hit.locator)
    return {"answer": select_answer(state["question"], evidence, services.model, services.check)}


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
