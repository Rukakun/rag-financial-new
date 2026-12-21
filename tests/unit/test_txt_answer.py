import pytest

from app.pipelines.query.txt_answer import NO_EVIDENCE, answer_txt, build_answer
from app.repositories.txt_search import TxtEvidence


def test_year_and_exact_quote_are_required():
    item = TxtEvidence("kb", "doc", "chunk", "年报.txt", 1, 1, 2, "2024年：365,863 百万元")
    matches = [{"source": 1, "first": 1, "last": 1}]
    assert build_answer("2024年", (item,), matches).citations == (item,)
    assert build_answer("2025年", (item,), matches).answer == NO_EVIDENCE
    with pytest.raises(ValueError):
        build_answer("2024年", (item,), [{"source": 1, "first": 1, "last": 2}])


def test_empty_scope_skips_models_and_search():
    assert answer_txt("净利润", {"kb": frozenset()}, None, None).answer == NO_EVIDENCE
