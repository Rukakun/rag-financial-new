"""验证离线问答流程的真实执行顺序和样例证据边界。"""

from app.pipelines.query.graph import query_graph
from app.pipelines.query.state import demo_input


def node_path(inputs):
    """从 LangGraph 的更新中读取实际运行的节点。"""
    return [name for step in query_graph.stream(inputs, stream_mode="updates") for name in step]


def test_chat_skips_retrieval():
    inputs = demo_input("你好")
    assert node_path(inputs) == ["understand", "answer"]
    assert query_graph.invoke(inputs)["citations"] == ()


def test_knowledge_answer_cites_only_scoped_evidence():
    inputs = demo_input()
    assert node_path(inputs) == ["understand", "enhance", "retrieve", "rank", "answer"]
    result = query_graph.invoke(inputs)
    assert result["queries"] == (inputs["question"],)
    assert len(result["citations"]) == 1
    assert result["citations"][0].document_id == "demo-doc"
    assert "[1]" in result["answer"]


def test_experiment_returns_evidence_without_answer():
    inputs = demo_input(mode="experiment")
    assert node_path(inputs) == ["understand", "enhance", "retrieve", "rank"]
    result = query_graph.invoke(inputs)
    assert result["evidence"]
    assert "answer" not in result
    assert "citations" not in result


def test_empty_scope_returns_no_evidence():
    inputs = {**demo_input(), "allowed_document_ids": ()}
    result = query_graph.invoke(inputs)
    assert result["candidates"] == result["evidence"] == result["citations"] == ()
    assert "没有可引用的证据" in result["answer"]
