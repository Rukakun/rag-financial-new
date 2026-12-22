"""结构化来源、切片边界、重建授权的离线回归。"""

import json
from dataclasses import replace

import pytest

from app.pipelines.ingest.document_metadata import DocumentMetadata
from app.pipelines.ingest.nodes.a_validate_document import NodeValidateDocument
from app.pipelines.ingest.nodes.b_parse_document import NodeParseDocument
from app.pipelines.ingest.nodes.c_clean_content import NodeCleanContent
from app.pipelines.ingest.nodes.e_split_chunks import NodeSplitChunks
from app.pipelines.ingest.nodes.f_enrich_metadata import NodeEnrichMetadata
from app.pipelines.ingest.parse_sources import ParserError
from app.pipelines.ingest.state import demo_state


def parse(path, content, **kwargs):
    path.write_text(content, encoding="utf8")
    state = replace(demo_state(), filename=path.name, document_path=path, **kwargs)
    for node in (NodeValidateDocument, NodeParseDocument, NodeCleanContent, NodeSplitChunks, NodeEnrichMetadata):
        state = node().process(state)
    return state


def test_json_report(tmp_path):
    data = {
        "source": "000123_青禾银行_2024年年度报告.pdf",
        "company": "青禾银行股份有限公司",
        "pages": [
            {
                "page": 5,
                "text_blocks": ["收入构成"],
                "tables": [
                    {
                        "header": ["项目", "2024", "2023"],
                        "caption_guess": "单位 百万元",
                        "quality": "ok",
                        "rows": [["贷款", 100, 85], ["其他", 45, 13]],
                    }
                ],
            }
        ],
    }
    s = parse(tmp_path / "2025-03-22.json", json.dumps(data))
    assert s.metadata.company == "青禾银行股份有限公司" and s.metadata.ticker == "000123"
    assert s.metadata.year == 2024 and s.metadata.document_type == "年报"
    parent, row = s.chunks[1:3]
    assert parent.row_count == 2 and row.parent_chunk_id == parent.chunk_id
    assert row.source_path == "$.pages[0].tables[0].rows[0]" and row.page == 5
    assert "2024=100" in s.search_texts[2].text and "百万元" in s.search_texts[2].text
    assert parent.text[row.paragraph_offset :][: len(row.text)] == row.text
    s = parse(tmp_path / "report.json", json.dumps(data), metadata=DocumentMetadata("手工", 2022))
    assert s.metadata.year == 2022 and s.metadata.company == "手工"


@pytest.mark.parametrize("ext", ["json", "jsonl"])
def test_records_never_merge_and_no_answer_leak(tmp_path, ext):
    values = [{"company": "甲", "year": 2021, "text": "收入100"}, {"company": "乙", "year": 2022, "text": "收入200"}]
    content = json.dumps(values) if ext == "json" else "\n".join(map(json.dumps, values))
    path = tmp_path / ("report." + ext)
    s = parse(path, content)
    assert len(s.chunks) == 2 and s.chunks[1].subject == "乙" and s.chunks[1].report_year == 2022
    assert "100" not in s.chunks[1].text
    for bad in ({"question": "Q", "answer": "A"}, {"nested": {"gold": "A"}}, {"prediction": 12}):
        with pytest.raises(ParserError, match="EVALUATION_DATA"):
            parse(path, json.dumps(bad))
    assert parse(path, '{"question":"Q","answer":"A"}', metadata=DocumentMetadata(document_type="FAQ")).chunks


def test_markdown_chunk_spans_and_tables(tmp_path):
    s = parse(
        tmp_path / "a.md",
        "# 甲\n\n第一段\n\n第二段\n\n## 乙\n\n"
        + "很长的句子。" * 440
        + "\n\n| 项目 | 金额 |\n|---|---|\n|收入|25|\n|成本|12|",
    )
    assert s.chunks[0].text == "# 甲\n第一段\n第二段"
    assert all(len(c.text) <= 1000 and c.section == "甲/乙" for c in s.chunks[1:])
    assert s.chunks[-3].row_count == 2 and s.chunks[-1].chunk_type == "table_row"


def test_rebuild_restricted_and_pending_version(conversation_app):
    client, _, db, admin, staff = conversation_app
    url = "/api/v1/documents/visible/reindex?kb_id=bank"
    assert client.post(url, json={}, headers=staff).status_code == 404
    db.rag_demo_ingest_tasks.insert_one(
        {"_id": "task-visible", "status": "COMPLETED", "options": {"graph_scope": "document"}}
    )
    result = client.post(url, json={"company": "青禾"}, headers=admin)
    assert result.status_code == 202
    row = db.rag_demo_ingest_tasks.find_one({"_id": result.json()["task_id"]})
    assert row["replaces"] == "task-visible" and row["options"]["graph_scope"] == "off"
    assert client.post(url, json={}, headers=admin).status_code == 409
    assert db.rag_demo_txt_publications.find_one({"document_id": "visible"})["task_id"] == "task-visible"
    assert client.get("/api/v1/knowledge-bases/bank/documents", headers=admin).json()["total"] == 2


def test_upload_json(conversation_app, tmp_path):
    client, _, _, admin, _ = conversation_app
    client.app.state.upload_root = tmp_path
    result = client.post(
        "/api/v1/knowledge-bases/bank/documents",
        files={"file": ("a.json", b'{"text":"test"}', "application/json")},
        headers=admin,
    )
    assert result.status_code == 202 and (tmp_path / (result.json()["task_id"] + ".json")).exists()
