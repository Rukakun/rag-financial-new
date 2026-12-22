"""一次理解问题并限定原文实体与年份。"""

from app.adapters.query_model import complete
from ..questions import decompose
from ..plan import PlanState, Understanding
from ..txt_answer import YEAR

from ..state import QueryState, QueryUpdate, demo_input, Intent


def understand(state: PlanState):
    """结合最近三轮记忆补全指代，模型故障仍允许普通召回。"""
    services = state["services"]
    question = state["question"]
    history = state.get("history", ())
    services.check()
    try:
        result = Understanding.model_validate_json(complete(services.model, question, "understand", history))
    except (ValueError, RuntimeError, LookupError, TypeError):
        result = Understanding(intent="KNOWLEDGE", degraded=True)
    if not history or not result.resolved.strip():
        result.resolved = question
    result.years = sorted({int(year) for year in YEAR.findall(result.resolved)})
    result.entities = list(dict.fromkeys(e for e in result.entities if e.strip() and e in result.resolved))[:12]
    result.subquestions = decompose(result)
    result.hyde = ""
    result.hyde_status = "skipped"
    return {"understanding": result}


def process(state: QueryState) -> QueryUpdate:
    """按固定规则识别问候语。"""
    intent: Intent = (
        "CHAT" if state["question"].strip(" ！!。") in {"你好", "您好"} else "KNOWLEDGE"
    )
    return {"intent": intent}


if __name__ == "__main__":
    print("模拟", process(demo_input("你好"))["intent"])
