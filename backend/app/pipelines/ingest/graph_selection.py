"""校验抽取范围，并以切片原始定位选择输入。"""

from dataclasses import dataclass

from .state import Chunk


@dataclass(frozen=True)
class GraphSelection:
    mode: str  # document、sections 或 pages
    sections: frozenset[str]  # 完整章节路径
    pages: frozenset[int]  # PDF 物理页码

    def select(self, chunks: tuple[Chunk, ...]) -> tuple[Chunk, ...]:
        return tuple(chunk for chunk in chunks if chunk.text and (
            self.mode == "document" or chunk.section in self.sections or chunk.page in self.pages
        ))


def parse_pages(text: str) -> frozenset[int]:
    pages = set()
    for value in text.split(","):
        bounds = value.strip().partition("-")
        start = int(bounds[0])
        end = int(bounds[2]) if bounds[1] else start
        if not 1 <= start <= end <= 500:
            raise ValueError("PDF 页码范围无效")
        pages.update(range(start, end + 1))
    return frozenset(pages)


def parse_selection(mode: str, sections: str, pages: str, *, is_pdf: bool) -> GraphSelection | None:
    """拒绝模式与范围字段不符的组合。"""
    if mode == "off" and not (sections or pages):
        return None
    if mode == "document" and not (sections or pages):
        return GraphSelection(mode, frozenset(), frozenset())
    if mode == "sections" and sections.strip() and not pages:
        values = frozenset(value.strip() for value in sections.splitlines() if value.strip())
        return GraphSelection(mode, values, frozenset())
    if mode == "pages" and is_pdf and pages.strip() and not sections:
        return GraphSelection(mode, frozenset(), parse_pages(pages))
    raise ValueError("图谱抽取范围无效")
