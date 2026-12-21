"""读取 PDF 版面表格和能够回查的书签章节。"""

from collections import Counter
from collections.abc import Iterator

import pymupdf


def page_sections(document) -> Iterator[str | None]:
    bookmarks = iter(sorted((entry for entry in document.get_toc() if entry[2] > 0), key=lambda entry: entry[2]))
    current = next(bookmarks, None)
    headings = {}
    for number in range(1, document.page_count + 1):
        while current is not None and current[2] <= number:
            level, title, _ = current
            headings = {depth: name for depth, name in headings.items() if depth < level}
            headings[level] = title
            current = next(bookmarks, None)
        yield "/".join(headings.values()) or None


def running_margins(document) -> set[str]:
    """识别至少三页重复的边缘文字。"""
    if document.page_count < 3:
        return set()
    counts = Counter()
    for page in document:
        counts.update({block[4].strip() for block in page.get_text("blocks")
                       if block[6] == 0 and is_margin(page, block) and block[4].strip()})
    return {line for line, count in counts.items() if count >= max(3, (document.page_count + 1) // 2)}


def is_margin(page, block) -> bool:
    return block[3] <= 36 or block[1] >= page.rect.height - 36


def read_page(page, recurring: set[str]) -> Iterator[str]:
    """按版面顺序输出正文块和识别出的表格行。"""
    tables = []
    try:
        if page.get_drawings():
            tables = [table for table in page.find_tables().tables if table.row_count > 1 and table.col_count > 1]
    except (RuntimeError, ValueError):
        pass
    segments = []
    for block in page.get_text("blocks"):
        if block[6] != 0 or (is_margin(page, block) and block[4].strip() in recurring):
            continue
        if any(pymupdf.Rect(table.bbox).contains(pymupdf.Rect(block[:4])) for table in tables):
            continue
        segments.append((block[1], block[0], block[4]))
    for table in tables:
        content = "\n".join(" | ".join((cell or "").replace("\n", " ") for cell in row)
                            for row in table.extract())
        segments.append((table.bbox[1], table.bbox[0], content))
    for _, _, text in sorted(segments):
        if text.strip():
            yield text
