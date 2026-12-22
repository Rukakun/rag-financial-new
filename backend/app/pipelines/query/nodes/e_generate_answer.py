"""按意图与证据产出有据、部分有据、拒答、澄清或闲聊回答。"""

from ..answer_text import CHAT_TEXT, CLARIFY_TEXT
from ..live_state import LiveState
from ..txt_answer import TxtAnswer, select_answer
from ..state import QueryState, QueryUpdate, demo_input


def answer(state: LiveState):
    """闲聊与澄清直接给固定文案，其余交给选证模型并校验引用。"""
    plan, services = state["understanding"], state["services"]
    if plan.intent == "CHAT":
        return {"answer": TxtAnswer(CHAT_TEXT, kind="CHAT")}
    if plan.clarify:
        return {"answer": TxtAnswer(CLARIFY_TEXT, kind="CLARIFY")}
    evidence = tuple(hit.locator or hit for hit in state["selected"] if hit.locator or hit.url)
    return {"answer": select_answer(plan.resolved, evidence, services.model, services.check)}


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
