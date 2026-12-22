"""验证原问保留、分析扩展上限与 HyDE 降级。"""

from types import SimpleNamespace

from app.pipelines.query.nodes import a_understand_query, b_enhance_query
from app.pipelines.query.plan import Options


def test_analysis_and_hyde_modes(monkeypatch):
    model_json = """{"intent":"ANALYSIS","years":[2023],"entities":["甲","乙","丙"],
        "rewrite":"比较甲乙2023年","expansions":["甲","乙","乙","丙","丁"],"conceptual":true}"""
    monkeypatch.setattr(a_understand_query, "complete", lambda *_: model_json)
    services = SimpleNamespace(check=lambda: None, model=None)
    state = {"question": "比较甲乙2024年", "options": Options(), "services": services}
    state.update(a_understand_query.understand(state))

    def fail(*args):
        raise RuntimeError

    monkeypatch.setattr(b_enhance_query, "complete", fail)
    plan = b_enhance_query.enhance(state)["understanding"]
    assert plan.years == [2024] and plan.entities == ["甲", "乙"]
    assert plan.rewrite == "" and len(plan.expansions) == 3
    assert plan.hyde_status == "failed" and plan.resolved == state["question"]
    state["options"] = Options(mode="fast")
    fast = b_enhance_query.enhance(state)["understanding"]
    assert not fast.expansions and fast.hyde_status == "skipped"
