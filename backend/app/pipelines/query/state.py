"""声明问答流程的输入和节点产物。"""

from dataclasses import dataclass
from typing import Literal, TypedDict

Mode = Literal["answer", "experiment"]
Intent = Literal["CHAT", "KNOWLEDGE"]


@dataclass(frozen=True)
class Evidence:
    """可回查到样例段落的证据。"""

    document_id: str  # 来源文档标识
    paragraph: int  # 来源段落
    text: str  # 虚构样例的原文


class QueryInput(TypedDict):
    """一次运行的初始输入。"""

    question: str  # 用户原问题
    mode: Mode  # 问答或检索实验
    allowed_document_ids: tuple[str, ...]  # 预设的样例文档范围


class QueryUpdate(TypedDict, total=False):
    """节点可以写入的状态字段。"""

    intent: Intent  # a 输出的意图
    queries: tuple[str, ...]  # b 输出的查询计划，首项为原问题
    candidates: tuple[Evidence, ...]  # c 输出的候选
    ranked: tuple[Evidence, ...]  # d 输出的去重排序结果
    evidence: tuple[Evidence, ...]  # d 输出的可引用证据
    answer: str  # e 输出的模拟回答
    citations: tuple[Evidence, ...]  # e 实际引用的证据


class QueryState(QueryInput, QueryUpdate):
    """输入与已执行节点的产物。"""


def demo_input(
    question: str = "青禾银行发行了绿色债券吗？",
    mode: Mode = "answer",
) -> QueryInput:
    """提供固定问题和模拟可读范围。"""
    return {"question": question, "mode": mode, "allowed_document_ids": ("demo-doc",)}
