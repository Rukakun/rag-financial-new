"""编排问答、闲聊和实验的 LangGraph 路径。"""

from langgraph.graph import END, START, StateGraph

from .base import logged_node
from .nodes import (
    a_understand_query,
    b_enhance_query,
    c_retrieve_candidates,
    d_rank_evidence,
    e_generate_answer,
)
from .state import QueryInput, QueryState, demo_input


def after_understanding(state: QueryState) -> str:
    """普通闲聊直接回答，实验模式继续召回。"""
    if state["mode"] == "answer" and state["intent"] == "CHAT":
        return "answer"
    return "enhance"


def after_ranking(state: QueryState) -> str:
    """实验模式交付排序与证据后结束。"""
    return END if state["mode"] == "experiment" else "answer"


builder = StateGraph(QueryState, input_schema=QueryInput)
builder.add_node("understand", logged_node("understand", a_understand_query.process))
builder.add_node("enhance", logged_node("enhance", b_enhance_query.process))
builder.add_node("retrieve", logged_node("retrieve", c_retrieve_candidates.process))
builder.add_node("rank", logged_node("rank", d_rank_evidence.process))
builder.add_node("answer", logged_node("answer", e_generate_answer.process))
builder.add_edge(START, "understand")
builder.add_conditional_edges("understand", after_understanding, ["answer", "enhance"])
builder.add_edge("enhance", "retrieve")
builder.add_edge("retrieve", "rank")
builder.add_conditional_edges("rank", after_ranking, [END, "answer"])
builder.add_edge("answer", END)
query_graph = builder.compile()


if __name__ == "__main__":
    for sample in (demo_input("你好"), demo_input(), demo_input(mode="experiment")):
        print("模拟问答流程", list(query_graph.stream(sample, stream_mode="updates")))
