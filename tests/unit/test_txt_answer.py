import pytest

from app.pipelines.query.answer_text import NO_EVIDENCE
from app.pipelines.query.txt_answer import answer_txt, build_answer
from app.repositories.txt_search import TxtEvidence


def _item(text):
    return TxtEvidence("kb", "doc", "chunk", "年报.txt", 1, 1, 2, text)


def test_year_and_exact_quote_are_required():
    item = _item("2024年：365,863 百万元")
    matches = [{"source": 1, "first": 1, "last": 1}]
    answer = build_answer("2024年", (item,), matches)
    assert answer.citations == (item,) and answer.kind == "EVIDENCE" and answer.missing == ()
    refused = build_answer("2025年", (item,), matches)
    assert refused.kind == "NO_EVIDENCE" and refused.citations == () and refused.missing == ("2025",)


def test_invalid_match_is_skipped_and_structure_still_fails():
    item = _item("2024年：365,863 百万元")
    for bad in ({"source": 1, "first": 1, "last": 2}, {"source": 2, "first": 1, "last": 1},
                {"source": "1", "first": 1, "last": 1}, "not-a-match"):
        skipped = build_answer("2024年", (item,), [bad])
        assert skipped.kind == "NO_EVIDENCE" and skipped.citations == ()
    with pytest.raises(ValueError):
        build_answer("2024年", (item,), [{"source": 1, "first": 1, "last": 1}] * 2)
    with pytest.raises(ValueError):
        build_answer("2024年", (item,), {"matches": []})


def test_empty_scope_skips_models_and_search():
    refused = answer_txt("净利润", {"kb": frozenset()}, None, None)
    assert refused.answer == NO_EVIDENCE and refused.kind == "NO_EVIDENCE" and refused.missing == ()
