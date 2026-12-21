"""校验文档标识和本地 TXT，保留通过校验的正文供解析。"""

import argparse
from dataclasses import replace
from pathlib import Path

from app.adapters.pdf_parser import open_pdf

from ..base import NodeBase, NodeExecutionError
from ..document_metadata import infer_metadata
from ..state import IngestState, demo_state


MAX_TXT_BYTES = 50 * 1024 * 1024


class NodeValidateDocument(NodeBase):
    """校验真实 TXT 或内存中的离线调试样例。"""

    name = "a_validate_document"

    def process(self, state: IngestState) -> IngestState:
        """检查标识与正文，返回本次校验后的状态。"""
        if any(not value.strip() for value in (
            state.task_id, state.knowledge_base_id, state.document_id, state.filename,
        )):
            raise ValueError("任务、知识库、文档标识和文件名均不能为空")
        if state.document_path is None:
            if not state.sample_text.strip():
                raise ValueError("样例正文不能为空")
            return replace(state, validated=True, validated_text=None)
        state = replace(state, metadata=infer_metadata(state.filename, state.metadata))
        path = state.document_path
        if not path.is_file():
            raise ValueError("文件不存在或不是普通文件")
        if path.stat().st_size > MAX_TXT_BYTES:
            raise ValueError("文件超过 50 MiB")
        if path.suffix.lower() == ".pdf":
            with open_pdf(path):
                return replace(state, validated=True)
        text = self._read_txt(path)
        return replace(state, validated=True, validated_text=text)

    def _read_txt(self, path: Path) -> str:
        """按字节限制读取本地普通文件，接受带 BOM 的 UTF-8。"""
        if path.suffix.lower() not in {".txt", ".md", ".markdown"}:
            raise ValueError("文本文件仅支持 TXT 与 Markdown")
        try:
            if not path.is_file():
                raise ValueError("TXT 文件不存在或不是普通文件")
            with path.open("rb") as stream:
                content = stream.read(MAX_TXT_BYTES + 1)
        except OSError:
            raise ValueError("TXT 文件无法读取") from None
        if len(content) > MAX_TXT_BYTES:
            raise ValueError("TXT 文件超过 50 MiB")
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ValueError("TXT 文件必须使用 UTF-8 编码") from None
        if not text.strip() or "\x00" in text:
            raise ValueError("TXT 正文不能为空或包含 NUL 字符")
        return text


def main() -> int:
    """运行固定样例，或校验指定的本地 TXT。"""
    parser = argparse.ArgumentParser(description="校验本地 TXT 文档")
    parser.add_argument("--file", type=Path)
    args = parser.parse_args()
    state = demo_state()
    node = NodeValidateDocument()
    if args.file is None:
        print("模拟校验", node(state).validated)
        return 0

    state = replace(state, filename=args.file.name, sample_text="", document_path=args.file)
    try:
        result = node(state)
    except NodeExecutionError as error:
        parser.exit(1, f"TXT 校验失败：{error.__cause__}\n")
    print("TXT 校验通过", result.validated)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
