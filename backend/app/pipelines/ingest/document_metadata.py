"""按手工、结构字段、文件名与封面顺序补充元数据。"""

import re
from dataclasses import dataclass, field

YEAR = re.compile(r"(?<!\d)(?:19|20)\d{2}(?!\d)")
TABLE_YEAR = re.compile(r"\| ((?:19|20)\d{2}) \| [+-]?\d[\d,]*(?:\.\d+)?%?$", re.MULTILINE)
COMPANY = re.compile(r"^([\u4e00-\u9fff]{2,20}?(?:银行|证券|保险|基金|股份有限公司))(?=[\s_\-（(0-9])")
TYPES = {
    "半年度报告": "半年报",
    "半年报": "半年报",
    "年度报告": "年报",
    "年报": "年报",
    "季度报告": "季报",
    "政策": "政策",
    "行业报告": "行业报告",
    "研报": "研报",
}


@dataclass(frozen=True)
class DocumentMetadata:
    company: str = ""  # 文件的明确主体
    year: int | None = None  # 报告期
    document_type: str = ""  # 文件类型

    ticker: str = ""  # 股票代码
    aliases: tuple[str, ...] = ()  # 公司别名
    metadata_sources: tuple[str, ...] = field(default=(), compare=False)  # 各字段来源

    def search_labels(self) -> str:
        """将已知主体、年份和类型放入增强文本。"""
        year = str(self.year) if self.year is not None else ""
        return " ".join(value for value in (self.company, self.ticker, year, self.document_type) if value)


def infer_metadata(filename: str, manual: DocumentMetadata) -> DocumentMetadata:
    return resolve(manual, DocumentMetadata(), filename, "")


def filename_fields(name):
    stem = re.split(r"[/\\]", name)[-1]
    coded = re.match(r"^(\d{6})[_\- ]+([^_\- ]+)", stem)
    company = COMPANY.match(stem)
    ticker = re.match(r"([A-Z]{1,6})[_\- ]+10-?[KQ]", stem)
    years = set(YEAR.findall(re.sub(r"(?:19|20)\d{2}[-.]\d{1,2}[-.]\d{1,2}", "", stem)))
    kind = next((value for key, value in TYPES.items() if key in stem), "")
    if re.search(r"10-?K|annual.report", stem, re.I):
        kind = "年报"
    elif re.search(r"10-?Q", stem, re.I):
        kind = "季报"
    if kind in ("政策", "研报", "行业报告"):
        years = set()
    return DocumentMetadata(
        coded[2] if coded else (company[1] if company else ""),
        int(next(iter(years))) if len(years) == 1 else None,
        kind,
        coded[1] if coded else (ticker[1] if ticker else ""),
    )


def resolve(manual, structured, filename, cover, source=""):
    cover = cover.replace("\xa0", " ")
    name = re.search(
        r"(?im)^\s*([A-Za-z][A-Za-z .&-]{1,60} (?:Inc\.?|Corp\.?|Corporation)|"
        r"[\u4e00-\u9fff]{2,30}股份有限公司)\s*$",
        cover,
    )
    year = re.search(
        r"(?:fiscal year ended.{0,26}?|年度报告\s*)((?:19|20)\d\d)|((?:19|20)\d\d)\s*年?年度报告", cover, re.I
    )
    report = re.search(r"10-?K\b|ANNUAL REPORT|年度报告", cover, re.I)
    fields = [
        ("手工", manual),
        ("结构字段", structured),
        ("来源文件名", filename_fields(source)),
        ("文件名", filename_fields(filename)),
        (
            "封面",
            DocumentMetadata(
                name[1] if name else "", int(year[1] or year[2]) if year else None, "年报" if report else ""
            ),
        ),
    ]
    values, sources = {}, []
    for key, label in zip(("company", "year", "document_type", "ticker"), ("主体", "报告年", "类型", "代码")):
        for origin, meta in fields:
            value = getattr(meta, key)
            if isinstance(value, str):
                value = value.strip()[:128]
            if value:
                values[key] = value
                sources.append(f"{label}·{origin}")
                break
    company = values.get("company", "")
    short = re.sub(r"(?:股份有限公司|有限公司| (?:Inc\.?|Corp\.?|Corporation))$", "", company, flags=re.I)
    aliases = tuple(dict.fromkeys(x for x in (*manual.aliases, *structured.aliases, short) if x and x != company))
    return DocumentMetadata(**values, aliases=aliases, metadata_sources=tuple(sources))


def resolve_metadata(state):
    cover = "\n".join(b.text for b in state.blocks[:40] if not b.source_path)[:3000]
    return resolve(state.metadata, state.structured_metadata, state.filename, cover, state.source_name)


def subject_texts(state):
    """文档与命名内容主体分别检索，未知主体保留文件名。"""
    meta = state.metadata
    result = {"document": " ".join((meta.search_labels(), *meta.aliases, state.filename)).strip()}
    for chunk in state.chunks:
        if chunk.subject and chunk.subject not in result and chunk.subject != meta.company:
            result[chunk.subject] = f"{chunk.subject} {meta.search_labels()}"
    return result
