"""按模式和通道建立独立的 Dense 查询。"""

from app.adapters.query_model import complete
from ..plan import PlanState
from ..txt_answer import YEAR

from ..state import QueryState, QueryUpdate, demo_input


def enhance(state: PlanState):
    """过滤重复改写和年份漂移，假设文本只交给专用召回列表。"""
    plan = state["understanding"].model_copy()
    options = state["options"]
    question = state["question"]
    enabled = "dense" in options.channels
    smart = enabled and options.mode == "smart"
    if not smart or plan.rewrite.strip() == question or set(YEAR.findall(plan.rewrite)) != set(YEAR.findall(question)):
        plan.rewrite = ""
    unique = dict.fromkeys(text.strip() for text in plan.expansions if text.strip())
    plan.expansions = []
    if smart and plan.intent == "ANALYSIS":
        plan.expansions = [
            text for text in unique if text not in (question, plan.rewrite)
            and set(map(int, YEAR.findall(text))).issubset(plan.years)
        ][:3]
    automatic = smart and options.hyde == "auto" and plan.conceptual and plan.intent != "CHAT"
    if enabled and (options.hyde == "on" or automatic):
        services = state["services"]
        services.check()
        try:
            plan.hyde = complete(services.model, question, "hyde")
            plan.hyde_status = "ok"
        except (ValueError, RuntimeError, LookupError, TypeError):
            plan.hyde_status = "failed"
    return {"understanding": plan}


def process(state: QueryState) -> QueryUpdate:
    """建立保留原问题的模拟查询计划。"""
    return {"queries": (state["question"],)}


if __name__ == "__main__":
    print("模拟", process(demo_input())["queries"])
