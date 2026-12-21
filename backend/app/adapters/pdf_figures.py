"""从 PDF 提取嵌入图片裁剪及其就近图注。"""

from collections.abc import Iterator
from pathlib import Path
import re

from pymupdf import Rect

from app.pipelines.ingest.state import FigureSource

from .pdf_parser import open_pdf

MAX_FIGURES = 8


def source_figures(path: Path) -> Iterator[FigureSource]:
    with open_pdf(path) as document:
        supplied = 0
        for page in document:
            for image in page.get_image_info():
                bounds = Rect(image["bbox"]) & page.rect
                if bounds.width < 72 or bounds.height < 54:
                    continue
                scale = min(1.8, 1200 / max(bounds.width, bounds.height))
                caption = nearby_caption(page, bounds)
                pixels = page.get_pixmap(dpi=max(1, int(scale * 72)), clip=bounds, alpha=False)
                yield FigureSource(page.number + 1, caption, pixels.tobytes("png"))
                supplied += 1
                if supplied >= MAX_FIGURES:
                    return


def nearby_caption(page, bounds) -> str:
    """只接受图片紧邻且以图表标记起始的原文。"""
    area = Rect(bounds.x0 - 20, bounds.y1, bounds.x1 + 20, bounds.y1 + 42) & page.rect
    for line in page.get_text(clip=area).splitlines():
        if re.match(r"^\s*(?:图\s*[:：\d]|表\s*[:：\d]|Figure\s+\d|Fig\.\s*\d|Table\s+\d)", line):
            return line.strip()
    return ""
