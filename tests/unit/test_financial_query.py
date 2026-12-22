"""模拟混合索引，验证预过滤、内容直返、逐项覆盖与确定性计数。"""

from contextlib import nullcontext
from dataclasses import replace
from types import SimpleNamespace

import mongomock
import pytest

from app.pipelines.query.coverage import complete_answer
from app.pipelines.query.evidence import unique
from app.pipelines.query.plan import Understanding
from app.pipelines.query.questions import decompose
from app.repositories.financial_index import predicate
from app.repositories.query_sources import Hit, Publication, vector_hits
from app.repositories.txt_search import TxtEvidence


@pytest.mark.parametrize("channel", ["dense", "sparse", "bm25"])
def test_scoped_direct(channel):
    row = Publication("kb", "doc", "version", "financial_chunks_v2", "BAAI/bge-m3", 1024, index_kind="financial_v2")

    def search(name, **params):
        assert name == row.vector_collection
        assert all(x in params["filter"] for x in ['kb_id == "kb"', 'document_id == "doc"', 'version_id == "version"'])
        item = dict(
            kb_id="kb",
            document_id="doc",
            version_id="version",
            model_id="BAAI/bge-m3",
            year=2024,
            filename="a.json",
            subject_name="青禾",
            content="营收",
            chunk_index=1,
            section_path="",
            asset_id="",
            page=1,
            paragraph=1,
            start_line=1,
            end_line=1,
            chunk_id="text",
        )
        return [[{"entity": item, "distance": 1}]]

    index = SimpleNamespace(
        config=SimpleNamespace(timeout_seconds=5), milvus=lambda: nullcontext(SimpleNamespace(search=search))
    )
    services = SimpleNamespace(index=index, check=lambda: None)
    data = "营收" if channel == "bm25" else {"bge_m3": ("BAAI/bge-m3", [1] * 1024, [(1, 1)])}
    assert vector_hits(services, [row], channel, data, 3)[0].text == "营收"
    with pytest.raises(ValueError):
        predicate([])


@pytest.mark.parametrize("quality,expected", [("ok", "EVIDENCE"), ("low", "PARTIAL")])
def test_two_questions(quality, expected):
    question = "2020 年 Alpha 总收入占比是多少？北美和欧盟共批准多少项适应症？"
    plan = Understanding(intent="KNOWLEDGE", resolved=question, entities=["Alpha"], years=[2020])
    plan.subquestions = decompose(plan)
    assert len(plan.subquestions) == 2
    db = mongomock.MongoClient().test
    scope = dict(knowledge_base_id="kb", task_id="version", document_id="doc")
    db.rag_demo_txt_publications.insert_one({**scope, "status": "READY"})
    db.rag_demo_source_blocks.insert_one(
        {
            **scope,
            "paragraph": 1,
            "table": {
                "quality": quality,
                "header": ["Condition", "Principal Markets"],
                "rows": [[str(i), "North America, European Union"] for i in range(14)],
            },
        }
    )
    first = TxtEvidence(
        "kb", "doc", "one", "a.pdf", 1, 1, 1, "Alpha accounted for approximately 43% of net revenues in 2020."
    )
    other = replace(first, chunk_id="other", text="Product " + first.text)
    table = replace(
        first,
        chunk_id="two",
        table_id="two",
        chunk_type="table",
        page=5,
        row_count=14,
        version_id="version",
        report_year=2020,
        text="Condition | Principal Markets",
        context="Alpha is approved",
        subject="Alpha",
        quality=quality,
    )
    selected = unique([Hit(c.chunk_id, c.text, 1, c) for c in [first, other, table]], question)
    assert len(selected) == 2
    services = SimpleNamespace(
        index=SimpleNamespace(mongo=lambda: nullcontext(db)),
        check=lambda: None,
        model=SimpleNamespace(
            request=lambda *_: {"choices": [{"message": {"content": '{"matches":[{"source":1,"first":1,"last":1}]}'}}]}
        ),
    )
    out = complete_answer({"services": services, "selected": selected, "understanding": plan})["answer"]
    assert out.kind == expected and out.answer.count("43%") == 1
    assert ("14 项" in out.answer) == (quality == "ok")
    assert bool(out.missing) == (quality != "ok")
