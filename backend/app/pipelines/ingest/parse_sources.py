"""把 Markdown、PDF 和 MinerU 解析结果统一为顺序内容块。"""

from hashlib import file_digest
from json import loads
from pathlib import Path
from re import match

from app.adapters.pdf_parser import open_pdf

from .state import ContentBlock


def markdown_blocks(text: str):
    """保留 Markdown 标记、原件行号和标题路径。"""
    section = {}
    lines = []
    start = 1
    fence = None
    for number, line in enumerate(text.split("\n"), 1):
        opening = match(r"^ {0,3}(`{3,}|~{3,})", line)
        if opening:
            marker = opening[1][0]
            fence = marker if fence is None else (None if fence == marker else fence)
        heading = match(r"^ {0,3}(#{1,6})\s+(.+)", line) if fence is None else None
        if heading or (not line.strip() and fence is None):
            if lines:
                yield "\n".join(lines), start, number - 1, "/".join(section.values()) or None
                lines.clear()
            if heading:
                level = len(heading[1])
                section = {depth: title for depth, title in section.items() if depth < level}
                section[level] = heading[2].strip()
        if line.strip() or fence is not None:
            if not lines:
                start = number
            lines.append(line)
    if lines:
        yield "\n".join(lines), start, start + len(lines) - 1, "/".join(section.values()) or None


def from_markdown(text: str):
    return tuple(ContentBlock(index, value, start, end, section=section)
                 for index, (value, start, end, section) in enumerate(markdown_blocks(text), 1))


def from_pdf(path: Path):
    """每页按版面顺序保留正文，行号为该块内行号。"""
    blocks = []
    with open_pdf(path) as document:
        for page in document:
            text = page.get_text(sort=True)
            if text.strip():
                blocks.append(ContentBlock(len(blocks) + 1, text, 1, len(text.split("\n")), page=page.number + 1))
    return tuple(blocks)


def from_manifest(original: Path, root: Path):
    """仅使用按原件 SHA-256 定位的预处理清单。"""
    with original.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    path = root / digest / "manifest.json"
    if not path.is_file():
        raise ParserError("PARSER_UNAVAILABLE")
    result = loads(path.read_text(encoding="utf-8"))
    if result.get("sha256") != digest or result.get("parser") != "mineru":
        raise ParserError("INVALID_PARSER_RESULT")
    return tuple(manifest_block(index, row) for index, row in enumerate(result["blocks"], 1))


def manifest_block(index: int, row: dict) -> ContentBlock:
    text = row["text"]
    page = row.get("page")
    section = row.get("section")
    if (not isinstance(text, str) or (page is not None and (type(page) is not int or not 1 <= page <= 500))
            or (section is not None and not isinstance(section, str))):
        raise ParserError("INVALID_PARSER_RESULT")
    return ContentBlock(index, text, 1, len(text.split("\n")), page=page, section=section)


class ParserError(ValueError):
    """任务可公开的解析错误码。"""
