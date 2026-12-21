"""使用 PyMuPDF 读取物理页码和页面文本。"""

from pathlib import Path

import pymupdf

MAX_PAGES = 500


def open_pdf(path: Path):
    """按实际文件内容检查 PDF 格式、加密状态和页数。"""
    try:
        document = pymupdf.open(path, filetype="pdf")
    except (pymupdf.FileDataError, OSError) as error:
        raise ValueError("PDF 文件无法打开") from error
    if not document.is_pdf or document.needs_pass or not 1 <= document.page_count <= MAX_PAGES:
        document.close()
        raise ValueError("PDF 格式、密码或页数不符合要求")
    return document
