"""编排在线问答及实验，两条路径共享前四个节点。"""

from langgraph.graph import END, START, StateGraph

from .base import timed
from .live_state import LiveState
from .nodes.a_understand_query import understand
from .nodes.b_enhance_query import enhance
from .nodes.c_retrieve_candidates import recall
from .nodes.d_rank_evidence import rank
from .nodes.e_generate_answer import answer


def route(state: LiveState):
    plan = state["understanding"]
    if not state["experiment"] and (plan.intent == "CHAT" or plan.clarify):
        return "answer"
    return "enhance"


builder = StateGraph(LiveState)
for name, node in (("understand", understand), ("enhance", enhance), ("retrieve", recall),
                   ("rank", rank), ("answer", answer)):
    builder.add_node(name, timed(name, node))
builder.add_edge(START, "understand")
builder.add_conditional_edges("understand", route, ["answer", "enhance"])
builder.add_edge("enhance", "retrieve")
builder.add_edge("retrieve", "rank")
builder.add_conditional_edges("rank", lambda state: END if state["experiment"] else "answer", [END, "answer"])
builder.add_edge("answer", END)
live_graph = builder.compile()
