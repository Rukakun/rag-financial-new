"""使用 PyMuPDF 读取物理页码和页面文本。"""

from contextlib import contextmanager
from pathlib import Path
from threading import Lock

import pymupdf

MAX_PAGES = 500
PDF_LOCK = Lock()


@contextmanager
def open_pdf(path: Path):
    """按实际文件内容检查 PDF 格式、加密状态和页数。"""
    # 入库与网页预览可能来自不同线程，串行执行整个 PDF 会话。
    with PDF_LOCK:
        try:
            document = pymupdf.open(path, filetype="pdf")
        except (pymupdf.FileDataError, OSError) as error:
            raise ValueError("PDF 文件无法打开") from error
        with document:
            if not document.is_pdf or document.needs_pass or not 1 <= document.page_count <= MAX_PAGES:
                raise ValueError("PDF 格式、密码或页数不符合要求")
            yield document


def render_pdf_page(path: Path, number: int) -> tuple[bytes, int]:
    """按物理页码渲染单页，限制像素尺寸并返回原件总页数。"""
    with open_pdf(path) as document:
        if not 1 <= number <= document.page_count:
            raise IndexError("PDF 页码超出范围")
        page = document[number - 1]
        scale = min(2, 1600 / max(page.rect.width, page.rect.height))
        image = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        return image.tobytes("png"), document.page_count
