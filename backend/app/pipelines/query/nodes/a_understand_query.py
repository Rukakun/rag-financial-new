"""一次理解问题并限定原文实体与年份。"""

from app.adapters.query_model import complete
from ..plan import PlanState, Understanding
from ..txt_answer import YEAR

from ..state import QueryState, QueryUpdate, demo_input, Intent


def understand(state: PlanState):
    """没有会话历史时保留原问，模型故障仍允许普通召回。"""
    services = state["services"]
    question = state["question"]
    services.check()
    try:
        result = Understanding.model_validate_json(complete(services.model, question, "understand"))
    except (ValueError, RuntimeError, LookupError, TypeError):
        result = Understanding(intent="KNOWLEDGE", degraded=True)
    result.resolved = question
    result.years = sorted({int(year) for year in YEAR.findall(question)})
    result.entities = list(dict.fromkeys(e for e in result.entities if e.strip() and e in question))[:12]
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
