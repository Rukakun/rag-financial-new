"""生成可定位的正文切片。"""

from collections.abc import Iterator
from dataclasses import replace

from ..base import NodeBase
from ..state import Chunk, ContentBlock, IngestState, demo_state


class NodeSplitChunks(NodeBase):
    """生成可定位的正文切片。"""

    name = "e_split_chunks"

    def process(self, state: IngestState) -> IngestState:
        """按文档和段落编号生成可回查的切片标识。"""
        if state.document_path is not None:
            originals = {block.paragraph: block for block in state.blocks}
            chunks = tuple(
                chunk
                for block in state.cleaned_blocks
                for chunk in self._split_block(state.document_id, block, originals[block.paragraph])
            )
            figure_chunks = tuple(
                Chunk(f"{state.document_id}-figure-{figure.asset_id}", figure.paragraph, figure.caption,
                      1, max(1, len(figure.caption.splitlines())), 0, figure.page, asset_id=figure.asset_id,
                      figure_kind=figure.kind or None, figure_title=figure.title or None)
                for figure in state.figure_descriptions if figure.asset_id is not None
            )
            return replace(state, chunks=chunks + figure_chunks)
        chunks = tuple(
            Chunk(f"{state.document_id}-{block.paragraph}", block.paragraph, block.text)
            for block in state.cleaned_blocks
        )
        return replace(state, chunks=chunks)


    @staticmethod
    def _split_block(document_id: str, block: ContentBlock, original: ContentBlock) -> Iterator[Chunk]:
        """优先整行切分，原始段落与字符偏移共同定位切片。"""
        limit = 1600
        offset = len(original.text) - len(original.text.lstrip())
        if original.start_line is None or original.text[offset:offset + len(block.text)] != block.text:
            raise ValueError("切片无法对应原始段落")
        start, line, part = 0, original.start_line + original.text[:offset].count("\n"), 1
        while start < len(block.text):
            end = min(start + limit, len(block.text))
            if end < len(block.text):
                end = split_boundary(block.text, start + limit // 2, end)
            text = block.text[start:end]
            breaks = text.count("\n")
            end_line = line + breaks - int(text.endswith("\n"))
            yield Chunk(
                f"{document_id}-{block.paragraph}-{part}",
                block.paragraph, text, line, end_line, offset + start, original.page, original.section,
            )
            start, line, part = end, line + breaks, part + 1


def split_boundary(text: str, lower: int, upper: int, separators=("\n\n", "\n", "。", "；", " ")) -> int:
    """依次寻找段落、行、句子、空格边界，找不到时按长度截断。"""
    if not separators:
        return upper
    separator, *remaining = separators
    index = text.rfind(separator, lower, upper)
    return index + len(separator) if index >= 0 else split_boundary(text, lower, upper, remaining)


if __name__ == "__main__":
    state = replace(
        demo_state(), cleaned_blocks=(ContentBlock(1, "青禾银行发行绿色债券。"),)
    )
    print("模拟切片", NodeSplitChunks()(state).chunks)
