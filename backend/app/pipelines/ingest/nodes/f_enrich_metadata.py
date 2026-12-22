"""将段落位置和图表说明补充到检索文本。"""

from dataclasses import replace

from ..base import NodeBase
from ..state import Chunk, FigureDescription, IngestState, SearchText, demo_state


class NodeEnrichMetadata(NodeBase):
    """将段落位置和图表说明补充到检索文本。"""

    name = "f_enrich_metadata"

    def process(self, state: IngestState) -> IngestState:
        """按段落位置补充说明，切片正文保持原样。"""
        descriptions_by_paragraph = {
            figure.paragraph: figure.description for figure in state.figure_descriptions
        }
        search_texts = []
        labels = state.metadata.search_labels()
        for chunk in state.chunks:
            text = f"第 {chunk.paragraph} 段\n{chunk.text}"
            if state.document_path is not None:
                if chunk.start_line is None or chunk.end_line is None:
                    raise ValueError("检索文本需要原文行范围")
                text = f"{state.filename} 第 {chunk.paragraph} 段（第 {chunk.start_line}–{chunk.end_line} 行）\n{chunk.text}"
            if chunk.page is not None:
                text = f"第 {chunk.page} 页\n{text}"
            if chunk.section:
                text = f"{chunk.section}\n{text}"
            description = descriptions_by_paragraph.get(chunk.paragraph)
            if description:
                figure_labels = " ".join(filter(None, (chunk.figure_kind, chunk.figure_title)))
                text = f"{text}\n图表模型说明：{figure_labels} {description}"
            if chunk.table_id:
                text = f"表格 {chunk.subject} {chunk.context}\n{text}"
                if chunk.row_index:
                    block = state.blocks[chunk.paragraph-1].table
                    row = block.rows[chunk.row_index-1]
                    text += "\n" + " ".join(f"{h}={v}" for h,v in zip(block.header,row))[:1500]
            if chunk.source_path:
                text = f"{chunk.source_path} {chunk.subject}\n{text}"
            if labels:
                text = f"{labels}\n{text}"
            search_texts.append(SearchText(chunk.chunk_id, text))
        manual = any(source == "报告年·手工" for source in state.metadata.metadata_sources)
        chunks = tuple(replace(c, report_year=state.metadata.year if manual else c.report_year or state.metadata.year)
                       for c in state.chunks)
        return replace(state, search_texts=tuple(search_texts), chunks=chunks)


if __name__ == "__main__":
    state = replace(
        demo_state(),
        chunks=(Chunk("demo-doc-2", 2, "图：收入构成"),),
        figure_descriptions=(FigureDescription(2, "模拟图表说明"),),
    )
    print("模拟检索文本", NodeEnrichMetadata()(state).search_texts)
