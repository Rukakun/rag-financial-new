"""读取 PDF 版面表格和能够回查的书签章节。"""

import re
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


def _annual_rows(page, table):
    """仅展开表头紧贴上边线、年份与各数值列一一对应的横线表。"""
    left, top, right, bottom = table.bbox
    cells = table.rows[0].cells[1:]
    if len(cells) < 2 or not all(cells):
        return None
    words = sorted((word for word in page.get_text("words")
                    if left <= word[0] < right and top - 18 <= word[1] and word[3] <= top),
                   key=lambda word: word[0])
    years = [word[4] for word in words]
    if len(words) != len(cells) or len(set(years)) != len(years):
        return None
    for word, cell in zip(words, cells, strict=True):
        if (not re.fullmatch(r"(?:19|20)\d{2}", word[4]) or abs(word[1] - words[0][1]) > 2
                or not cell[0] <= word[0] < word[2] <= cell[2]):
            return None
    lines = []
    heading = ""
    rows = table.extract()
    for index, (label, *values) in enumerate(rows):
        if not label or len(values) != len(years):
            return None
        if not any(values):
            if index == len(rows) - 1 or not any(rows[index + 1][1:]):
                return None
            heading = label
            continue
        if not all(re.fullmatch(r"[+-]?\d[\d,]*(?:\.\d+)?%?", value or "") for value in values):
            return None
        for year, value in zip(years, values, strict=True):
            lines.append(" | ".join(filter(None, (heading, label, year, value))))
    if lines:
        # PDF 文本块的尾随空格可能略超出末列的字形边界。
        return pymupdf.Rect(left, min(word[1] for word in words), right + 3, bottom), "\n".join(lines)
    return None


def _page_tables(page):
    """优先保留网格表，缺少竖线时尝试按文字位置识别年度列。"""
    if not page.get_drawings():
        return []
    tables = []
    for table in page.find_tables().tables:
        if table.row_count > 1 and table.col_count > 1:
            content = "\n".join(" | ".join((cell or "").replace("\n", " ") for cell in row)
                                for row in table.extract())
            tables.append((pymupdf.Rect(table.bbox), content))
    if tables:
        return tables
    for table in page.find_tables(vertical_strategy="text", horizontal_strategy="lines").tables:
        if table.row_count > 1 and (annual := _annual_rows(page, table)):
            tables.append(annual)
    return tables


def _aligned_text(lines):
    """无框表必须有至少三行、列数一致且各列起点对齐。"""
    rows=[]
    for line in lines:
        text="".join(s["text"] for s in line["spans"]).strip()
        if not text:
            continue
        x,y=line["bbox"][:2]
        if not rows or abs(y-rows[-1][0][1])>2:
            rows.append([])
        rows[-1].append((x,y,text))
    if len(rows)<3 or len(rows[0])<2:
        return None
    if any(len(row)!=len(rows[0]) or any(abs(cell[0]-base[0])>10
               for cell,base in zip(row,rows[0])) for row in rows):
        return None
    if any(b[0]-a[0]<20 for a,b in zip(rows[0],rows[0][1:])):
        return None
    return "\n".join(" | ".join(cell[2] for cell in row) for row in rows)


def read_page(page, recurring: set[str]) -> Iterator[str]:
    for text,_ in read_layout(page,recurring):
        yield text


def read_layout(page, recurring: set[str]):
    """按版面顺序输出正文块和识别出的表格行。"""
    tables = []
    try:
        tables = _page_tables(page)
    except (RuntimeError, ValueError):
        pass
    segments = []
    aligned={b["number"]:_aligned_text(b["lines"])
             for b in page.get_text("dict",flags=pymupdf.TEXTFLAGS_TEXT)["blocks"] if b["type"]==0}
    for block in page.get_text("blocks"):
        if block[6] != 0 or (is_margin(page, block) and block[4].strip() in recurring):
            continue
        if any(bounds.contains(pymupdf.Rect(block[:4])) for bounds, _ in tables):
            continue
        segments.append((block[1], block[0], aligned.get(block[5]) or block[4],tuple(block[:4])))
    for bounds, content in tables:
        segments.append((bounds.y0, bounds.x0, content,tuple(bounds)))
    for _, _, text, bbox in sorted(segments):
        if text.strip():
            yield text,bbox
