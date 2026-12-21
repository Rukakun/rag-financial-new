"""检查解析后的章节、页码与原文定位。"""

from dataclasses import replace
from hashlib import sha256
from json import dumps

import pymupdf

from app.pipelines.ingest.nodes.a_validate_document import NodeValidateDocument
from app.pipelines.ingest.nodes.b_parse_document import NodeParseDocument
from app.pipelines.ingest.nodes.c_clean_content import NodeCleanContent
from app.pipelines.ingest.nodes.e_split_chunks import NodeSplitChunks
from app.pipelines.ingest.state import demo_state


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
