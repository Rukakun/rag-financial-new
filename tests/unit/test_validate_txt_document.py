"""验证 A 节点的真实 TXT 格式、编码和大小边界。"""

from dataclasses import replace

import pytest

from app.pipelines.ingest.graph import run_ingest
from app.pipelines.ingest.nodes import a_validate_document as validator
from app.pipelines.ingest.state import demo_state


def test_validate_txt_keeps_the_decoded_snapshot(tmp_path):
    path = tmp_path / "report.TXT"
    text = "年报\r\n第二行\n"
    path.write_bytes(text.encode("utf-8-sig"))
    state = replace(demo_state(), filename=path.name, sample_text="", document_path=path)

    result = validator.NodeValidateDocument().process(state)

    assert result.validated
    assert result.validated_text == text
    assert not state.validated


@pytest.mark.parametrize(("name", "content", "error"), [
    ("report.pdf", b"plain text", "仅支持"),
    ("missing.txt", None, "不存在"),
    ("empty.txt", b" \r\n", "不能为空"),
    ("legacy.txt", b"\xff", "UTF-8"),
    ("binary.txt", b"\x00data", "NUL"),
])
def test_validate_txt_rejects_unsupported_files(tmp_path, name, content, error):
    path = tmp_path / name
    if content is not None:
        path.write_bytes(content)
    state = replace(demo_state(), filename=path.name, document_path=path)
    with pytest.raises(ValueError, match=error):
        validator.NodeValidateDocument().process(state)


def test_validate_txt_rejects_oversize_content(tmp_path, monkeypatch):
    path = tmp_path / "report.txt"
    path.write_bytes(b"12345")
    monkeypatch.setattr(validator, "MAX_TXT_BYTES", 4)
    state = replace(demo_state(), filename=path.name, document_path=path)
    with pytest.raises(ValueError, match="超过"):
        validator.NodeValidateDocument().process(state)


def test_offline_graph_does_not_process_a_real_file_as_a_sample(tmp_path):
    state = replace(demo_state(), document_path=tmp_path / "report.txt")
    with pytest.raises(ValueError, match="仅支持运行 A 节点"):
        run_ingest(state)
