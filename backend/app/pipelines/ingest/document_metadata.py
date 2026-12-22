"""使用用户提供的元数据，缺失字段只从明确的文件名提取。"""

import re
from dataclasses import dataclass

YEAR = re.compile(r"(?<!\d)(?:19|20)\d{2}(?!\d)")
TABLE_YEAR = re.compile(r"\| ((?:19|20)\d{2}) \| [+-]?\d[\d,]*(?:\.\d+)?%?$", re.MULTILINE)
COMPANY = re.compile(r"^([\u4e00-\u9fff]{2,20}?(?:银行|证券|保险|基金|股份有限公司))(?=[\s_\-（(0-9])")
TYPES = {"半年度报告": "半年报", "半年报": "半年报", "年度报告": "年报", "年报": "年报", "季度报告": "季报"}


@dataclass(frozen=True)
class DocumentMetadata:
    company: str = ""  # 文件的明确主体
    year: int | None = None  # 报告期
    document_type: str = ""  # 文件类型

    def search_labels(self) -> str:
        """将已知主体、年份和类型放入增强文本。"""
        year = str(self.year) if self.year is not None else ""
        return " ".join(value for value in (self.company, year, self.document_type) if value)


def infer_metadata(filename: str, manual: DocumentMetadata) -> DocumentMetadata:
    matched = set(YEAR.findall(filename))
    year = int(next(iter(matched))) if len(matched) == 1 else None
    company = COMPANY.match(filename)
    kind = next((value for key, value in TYPES.items() if key in filename), "")
    return DocumentMetadata(manual.company.strip() or (company[1] if company else ""),
                            manual.year if manual.year is not None else year,
                            manual.document_type.strip() or kind)
