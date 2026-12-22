"""验证回答类型、缺口说明、澄清与拒答，以及假设文本不进入回答。"""

import json
from types import SimpleNamespace

from app.pipelines.query.answer_text import CHAT_TEXT, CLARIFY_TEXT, gap_note
from app.pipelines.query.nodes import e_generate_answer
from app.pipelines.query.plan import Understanding
from app.pipelines.query.txt_answer import build_answer
from app.repositories.query_sources import Hit
from app.repositories.txt_search import TxtEvidence


def _item(text, document="doc"):
    return TxtEvidence("kb", document, f"{document}-chunk", f"{document}.txt", 1, 1, 1, text)


def _hit(text):
    return Hit(key="kb/doc/chunk", text=text, score=1.0, locator=_item(text))


class ModelStub:
    """按固定行范围返回选证结果，并记录送入模型的内容。"""

    def __init__(self, matches):
        self.matches = matches
        self.requests = []

    def request(self, endpoint, model, payload):
        self.requests.append(payload)
        return {"choices": [{"message": {"content": json.dumps({"matches": self.matches})}}]}


def _answer(plan, model, selected):
    services = SimpleNamespace(model=model, check=lambda: None)
    return e_generate_answer.answer({"understanding": plan, "services": services, "selected": selected})["answer"]


def test_partial_answer_explains_missing_year():
    item = _item("2024年净利润 365,863 百万元")
    answer = build_answer("2023年和2024年净利润", (item,), [{"source": 1, "first": 1, "last": 1}])
    assert answer.kind == "PARTIAL" and answer.missing == ("2023",) and answer.citations == (item,)
    assert answer.answer.split("\n\n")[0] == "2024年净利润 365,863 百万元 [1]"
    assert gap_note(("2023",)) in answer.answer


def test_conflicting_sources_keep_separate_citations():
    first = _item("2024年净利润 100 百万元", "doc1")
    second = _item("2024年净利润 120 百万元", "doc2")
    answer = build_answer("2024年净利润", (first, second),
                          [{"source": 1, "first": 1, "last": 1}, {"source": 2, "first": 1, "last": 1}])
    assert answer.kind == "EVIDENCE" and answer.citations == (first, second)
    assert answer.answer.count("[1]") == 1 and answer.answer.count("[2]") == 1


def test_chat_and_clarify_skip_evidence_model():
    chat = _answer(Understanding(intent="CHAT"), None, [])
    assert chat.kind == "CHAT" and chat.answer == CHAT_TEXT and chat.citations == ()
    clarify = _answer(Understanding(intent="KNOWLEDGE", clarify=True), None, [])
    assert clarify.kind == "CLARIFY" and clarify.answer == CLARIFY_TEXT and clarify.citations == ()


def test_missing_year_is_refused_without_other_year():
    text = "2022年净利润 100 百万元"
    model = ModelStub([{"source": 1, "first": 1, "last": 1}])
    answer = _answer(Understanding(intent="KNOWLEDGE", resolved="2024年净利润"), model, [_hit(text)])
    assert answer.kind == "NO_EVIDENCE" and answer.citations == () and answer.missing == ("2024",)
    assert "2022" not in answer.answer


def test_hyde_text_never_enters_answer_citations_or_model():
    text = "2024年净利润 365,863 百万元"
    model = ModelStub([{"source": 1, "first": 1, "last": 1}])
    plan = Understanding(intent="KNOWLEDGE", resolved="2024年净利润", hyde_status="ok",
                         hyde="假设 2024 年净利润为 999,999 百万元")
    answer = _answer(plan, model, [_hit(text)])
    assert answer.kind == "EVIDENCE" and answer.answer == "2024年净利润 365,863 百万元 [1]"
    assert "999,999" not in json.dumps(model.requests, ensure_ascii=False)
