"""验证真实 TXT 的切片可按原始段落和位置回查。"""

from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from app.pipelines.ingest.nodes.a_validate_document import NodeValidateDocument
from app.pipelines.ingest.nodes.b_parse_document import NodeParseDocument
from app.pipelines.ingest.nodes.c_clean_content import NodeCleanContent
from app.pipelines.ingest.nodes.d_describe_figures import NodeDescribeFigures
from app.pipelines.ingest.nodes.e_split_chunks import NodeSplitChunks
from app.pipelines.ingest.nodes.j_verify_and_publish import NodeVerifyAndPublish
from app.pipelines.ingest.state import Chunk, ContentBlock, Relation, demo_state


def test_split_txt_keeps_source_and_no_fake_figures(tmp_path):
    path = tmp_path / "report.txt"
    path.write_bytes(("  图：财务数据\r\n" + "金额（百万元） 365,863 " * 100 + "\r\n").encode())
    state = replace(demo_state(), filename=path.name, document_path=path)
    for node in (
        NodeValidateDocument(), NodeParseDocument(), NodeCleanContent(),
        NodeDescribeFigures(), NodeSplitChunks(),
    ):
        state = node(state)

    assert len(state.chunks) > 1
    assert not state.figure_descriptions
    assert all(len(chunk.text) <= 1600 for chunk in state.chunks)
    # 重叠窗口应逐字覆盖正文，不得丢失原始位置。
    positions = set()
    for chunk in state.chunks:
        positions.update(range(chunk.paragraph_offset, chunk.paragraph_offset + len(chunk.text)))
    assert positions == set(range(2, 2 + len(state.cleaned_blocks[0].text)))
    for chunk in state.chunks:
        start = chunk.paragraph_offset
        assert state.blocks[0].text[start:start + len(chunk.text)] == chunk.text
    assert state.chunks[0].start_line == 1
    assert state.chunks[-1].end_line == 2

@pytest.mark.parametrize("failure", ["source", "index", "relations"])
def test_j_does_not_publish_when_verification_fails(failure):
    publication = Mock()
    relations = Mock()
    relations.read.return_value = ()
    state = replace(
        demo_state(), document_path=Path("report.txt"),
        blocks=(ContentBlock(1, "年报", 1, 1),),
        chunks=(Chunk("c1", 1, "年报", 1, 1, 1 if failure == "source" else 0),),
        indexed_chunk_ids=("c1",), graph_ready=failure == "relations",
    )
    if failure == "index":
        publication.verify_indexes.side_effect = ValueError("索引回读失败")
    if failure == "relations":
        relations.read.return_value = (Relation("甲", "发行", "债券", "c1"),)

    with pytest.raises(ValueError):
        NodeVerifyAndPublish(publication, relations).process(state)

    publication.publish.assert_not_called()
