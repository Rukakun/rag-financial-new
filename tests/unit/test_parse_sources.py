"""检查解析后的章节、页码与原文定位。"""

from dataclasses import replace
from hashlib import sha256
from json import dumps

import pymupdf

from app.pipelines.ingest.nodes.a_validate_document import NodeValidateDocument
from app.pipelines.ingest.nodes.b_parse_document import NodeParseDocument
from app.pipelines.ingest.nodes.c_clean_content import NodeCleanContent
from app.pipelines.ingest.nodes.e_split_chunks import NodeSplitChunks, split_boundary
from app.pipelines.ingest.state import demo_state
from app.pipelines.ingest.document_metadata import DocumentMetadata, infer_metadata


def parse(path, **options):
    state = replace(demo_state(), document_path=path, filename=path.name, **options)
    for node in (NodeValidateDocument(), NodeParseDocument(), NodeCleanContent(), NodeSplitChunks()):
        state = node(state)
    return state.chunks


def test_markdown_keeps_source_lines_and_headings(tmp_path):
    path = tmp_path / "report.md"
    path.write_text("# 年报\n\n## 财务\n\n| 百万元 | 365,863 |", encoding="utf-8")
    table = parse(path)[-1]
    assert (table.section, table.start_line, table.text) == ("年报/财务", 5, "| 百万元 | 365,863 |")


def test_pdf_and_mineru_manifest_keep_page(tmp_path):
    path = tmp_path / "report.pdf"
    with pymupdf.open() as pdf:
        pdf.new_page()
        pdf.new_page().insert_text((72, 72), "Revenue: 365,863 CNY million")
        pdf.save(path)
    assert parse(path)[0].page == 2
    digest = sha256(path.read_bytes()).hexdigest()
    manifest = tmp_path / digest / "manifest.json"
    manifest.parent.mkdir()
    picture = manifest.parent / "chart.png"
    with pymupdf.open(path) as pdf:
        picture.write_bytes(pdf[1].get_pixmap().tobytes("png"))
    manifest.write_text(dumps({"parser": "mineru", "sha256": digest, "blocks": [
        {"type": "table", "text": "Revenue: 365,863 CNY million", "page": 2, "section": "Financials",
         "image_ref": "chart.png"},
    ]}), encoding="utf-8")
    chunk = parse(path, parser="mineru", mineru_root=tmp_path)[0]
    assert chunk.page == 2 and chunk.section == "Financials"
    state = replace(demo_state(), document_path=path, filename=path.name, parser="mineru", mineru_root=tmp_path)
    result = NodeParseDocument()(NodeValidateDocument()(state))
    assert len(result.parsed_figures) == 1 and result.parsed_figures[0].page == 2


def test_pdf_table_bookmark_and_running_header(tmp_path):
    path = tmp_path / "layout.pdf"
    with pymupdf.open() as pdf:
        for _ in range(3):
            page = pdf.new_page()
            page.insert_text((72, 24), "Running header")
            page.insert_text((72, 72), "Report body")
        page = pdf[1]
        for x in (60, 180, 300):
            page.draw_line((x, 100), (x, 160))
        for y in (100, 130, 160):
            page.draw_line((60, y), (300, y))
        for x, y, value in ((70, 118, "Metric"), (190, 118, "CNY million"),
                            (70, 148, "Revenue"), (190, 148, "365,863")):
            page.insert_text((x, y), value)
        pdf.set_toc([[1, "Financials", 2]])
        pdf.save(path)
    chunks = parse(path)
    table = next(chunk for chunk in chunks if "Revenue | 365,863" in chunk.text)
    assert (table.page, table.section) == (2, "Financials")
    assert "Metric | CNY million" in table.text
    assert all("Running header" not in chunk.text for chunk in chunks)


def test_metadata_and_split_fallback():
    found = infer_metadata("青禾银行-2025年半年度报告.pdf", DocumentMetadata(year=2024))
    assert found == DocumentMetadata("青禾银行", 2024, "半年报")
    assert split_boundary("甲甲。乙乙乙", 2, 5) == 3
