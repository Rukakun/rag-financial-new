"""按阅读顺序解析 TXT 并保留原文行号。"""

import argparse
from collections.abc import Iterator
from itertools import chain
from dataclasses import replace
from pathlib import Path

from .a_validate_document import NodeValidateDocument

from ..parse_sources import ParserError, from_manifest, from_markdown, from_pdf, manifest_block
from ..base import NodeBase
from ..state import ContentBlock, IngestState, demo_state


class NodeParseDocument(NodeBase):
    """按阅读顺序解析 TXT 并保留原文行号。"""

    name = "b_parse_document"

    def process(self, state: IngestState) -> IngestState:
        """按阅读顺序生成带段落编号的内容块。"""
        if state.document_path is not None:
            if not state.validated:
                raise ValueError("解析需要已校验的原件")
            blocks = self._parse_source(state)
            if not any(block.text.strip() for block in blocks):
                raise ParserError("EMPTY_DOCUMENT")
            return replace(state, blocks=blocks)
        paragraphs = [line for line in state.sample_text.splitlines() if line.strip()]
        blocks = tuple(
            ContentBlock(paragraph=position, text=line)
            for position, line in enumerate(paragraphs, start=1)
        )
        return replace(state, blocks=blocks)


    def _parse_source(self, state: IngestState) -> tuple[ContentBlock, ...]:
        suffix = state.document_path.suffix.lower()
        if suffix in {".md", ".markdown"}:
            return from_markdown(state.validated_text)
        if suffix == ".txt":
            return tuple(self._parse_txt(state.validated_text))
        if state.parser == "mineru":
            if state.mineru_root is None:
                raise ParserError("PARSER_UNAVAILABLE")
            return from_manifest(state.document_path, state.mineru_root)
        if state.parser == "mineru_api":
            if state.parse_pdf_remote is None:
                raise ParserError("MINERU_UNCONFIGURED")
            rows = state.parse_pdf_remote(state.document_path)
            return tuple(manifest_block(index, {"text": row.get("text") or row.get("table_body") or "",
                                                "page": row["page_idx"] + 1})
                         for index, row in enumerate(rows, 1))
        return from_pdf(state.document_path)

    @staticmethod
    def _parse_txt(text: str) -> Iterator[ContentBlock]:
        """空白行划分段落，段内保留原始换行及行号。"""
        paragraph = 0
        lines = []
        start = 1
        for number, line in enumerate(chain(text.split("\n"), ("",)), start=1):
            if line.strip():
                if not lines:
                    start = number
                lines.append(line)
            elif lines:
                paragraph += 1
                yield ContentBlock(paragraph, "\n".join(lines), start, number - 1)
                lines.clear()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="解析本地 TXT")
    parser.add_argument("--file", type=Path)
    args = parser.parse_args()
    state = demo_state()
    if args.file:
        state = replace(state, document_path=args.file, filename=args.file.name)
        state = NodeValidateDocument()(state)
    result = NodeParseDocument()(state)
    if args.file:
        print("TXT 段落与行范围", [(b.paragraph, b.start_line, b.end_line) for b in result.blocks])
    else:
        print("模拟解析", result.blocks)
