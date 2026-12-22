"""财报表格保留表头、完整行、单元格位置和抽取质量。"""

import re
from dataclasses import dataclass
from html.parser import HTMLParser


@dataclass(frozen=True)
class Table:
    header: tuple[str, ...]  # 表头
    rows: tuple[tuple[str, ...], ...]  # 数据行，保留空格位
    caption: str  # 题注与单位
    quality: str  # 低质量表不可计数
    original_id: str  # 源表标识

    def render(self):
        return "\n".join(" | ".join(row) for row in (self.header, *self.rows) if row)


def grid(header, rows, caption="", quality="ok", original_id=""):
    def norm(row):
        if not isinstance(row, (list, tuple)):
            raise ValueError("表格行格式无效")
        return tuple(" ".join(str(cell).split()) if cell is not None else "" for cell in row)

    head = norm(header or [])
    body = tuple(cells for row in rows if any(cells := norm(row)))
    if (
        not body
        or len(body) != len(rows)
        or not head
        or not all(head)
        or any(len(row) != len(head) or not row[0] for row in body)
    ):
        quality = "low"
    return Table(head, body, caption, quality, original_id)


class HtmlGrid(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.cell = None
        self.quality = "ok"

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th") and self.rows:
            if any(k in ("rowspan", "colspan") and v != "1" for k, v in attrs):
                self.quality = "low"
            self.cell = []
        elif tag == "br":
            self.handle_data(" ")

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.rows[-1].append("".join(self.cell))
            self.cell = None


def parse_table(text):
    tag = re.search(r"<table\b", text, re.I)
    if tag:
        html = HtmlGrid()
        html.feed(text)
        if len(html.rows) >= 2:
            quality = html.quality if "</table>" in text.lower() else "low"
            return grid(html.rows[0], html.rows[1:], text[: tag.start()].strip(), quality)
    lines = text.strip().splitlines()
    if len(lines) < 2 or any("|" not in line for line in lines):
        return None
    rows = [line.strip().strip("|").split("|") for line in lines]
    if all(re.fullmatch(r"\s*:?-+:?\s*", item) for item in rows[1]):
        del rows[1]
    if len(rows) > 1:
        return grid(rows[0], rows[1:])
