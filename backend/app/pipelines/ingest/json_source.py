"""按财报物理页或独立 JSON 记录解析，不导入评测答案。"""

import json
import re
from dataclasses import replace

from .document_metadata import DocumentMetadata, YEAR
from .parse_sources import ParserError
from .state import ContentBlock
from .tables import grid

EVALUATION = {
    "gold",
    "gold_answer",
    "prediction",
    "predictions",
    "pred",
    "ground_truth",
    "prompt",
    "label",
    "expected_answer",
    "reference_answer",
    "答案",
    "标准答案",
}


def validate(value, faq):
    if isinstance(value, dict):
        keys = {key.lower() for key in value}
        if keys & EVALUATION or not faq and keys & {"question", "answer", "answers", "问题"}:
            raise ParserError("EVALUATION_DATA")
        for child in value.values():
            validate(child, faq)
    elif isinstance(value, list):
        for child in value:
            validate(child, faq)
    elif isinstance(value, str) and "\0" in value:
        raise ValueError("JSON 字符无效")


def metadata(record):
    def field(*keys):
        for key in keys:
            v = record.get(key)
            if type(v) in (str, int) and str(v).strip():
                return str(v).strip()[:128]
        return ""

    year = field("report_year", "报告年度", "year", "fiscal_year")
    aliases = record.get("aliases", [])
    if not isinstance(aliases, list):
        aliases = []
    return DocumentMetadata(
        field("company", "company_name", "公司名称", "subject", "主体"),
        int(year) if YEAR.fullmatch(year) else None,
        field("document_type", "doc_type", "文档类型"),
        field("ticker", "stock_code", "股票代码"),
        tuple(a[:128] for a in aliases[:16] if isinstance(a, str)),
    )


def report_blocks(pages):
    section = None
    for i, page in enumerate(pages):
        number = page["page"]
        if type(number) is not int or not 1 <= number <= 100000:
            raise ValueError("物理页码无效")
        if not all(isinstance(page.get(k, []), list) for k in ("text_blocks", "tables")):
            raise ValueError("正文块及表格必须为数组")
        path = f"$.pages[{i}]"
        for j, text in enumerate(page.get("text_blocks", [])):
            if isinstance(text, dict):
                text = text["text"]
            if not isinstance(text, str):
                raise ValueError("正文无效")
            if len(text.strip()) < 80 and re.match(r"^(第[一二三四五六七八九十百0-9]+[章节]|#{1,6}\s)", text.strip()):
                section = text.strip()
            yield ContentBlock(
                0, text, 1, text.count("\n") + 1, number, section=section, source_path=f"{path}.text_blocks[{j}]"
            )
        for j, table in enumerate(page.get("tables", [])):
            data = grid(
                table.get("header", []),
                table["rows"],
                table.get("caption_guess") or "",
                table.get("quality", "ok"),
                str(table.get("table_id", "")),
            )
            text = data.render() or table.get("linearized") or ""
            yield ContentBlock(
                0,
                text,
                1,
                text.count("\n") + 1,
                number,
                section=section,
                source_path=f"{path}.tables[{j}]",
                table=data,
            )


def parse_json(state, lines):
    try:
        text = state.validated_text
        if lines:
            records = [(i, json.loads(line)) for i, line in enumerate(text.splitlines(), 1) if line.strip()]
            data = [row for _, row in records]
        else:
            data = json.loads(text)
            records = list(enumerate(data if isinstance(data, list) else [data], 1))
        validate(data, state.metadata.document_type.upper() == "FAQ")
        root = data if isinstance(data, dict) else {}
        source = root.get("source", "")
        if (
            "pages" in root
            and isinstance(root["pages"], list)
            and any(isinstance(page, dict) and ("tables" in page or "text_blocks" in page) for page in root["pages"])
        ):
            blocks = list(report_blocks(root["pages"]))
        else:
            blocks = []
            for i, record in records:
                if not isinstance(record, dict) or not record:
                    raise ValueError("需要非空记录对象")
                locator = f"line:{i}" if lines else ("$" if root else f"$[{i - 1}]")
                body = "\n".join(f"{key} = {json.dumps(v, ensure_ascii=False)}" for key, v in record.items())
                blocks.append(
                    ContentBlock(
                        i,
                        body,
                        i,
                        i,
                        section=record.get("title") if isinstance(record.get("title"), str) else None,
                        source_path=locator,
                        record_metadata=metadata(record),
                    )
                )
        return replace(
            state,
            blocks=tuple(replace(b, paragraph=i) for i, b in enumerate(blocks, 1)),
            structured_metadata=metadata(root),
            source_name=source if isinstance(source, str) else "",
        )
    except ParserError:
        raise
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError) as exc:
        raise ParserError("INVALID_JSON") from exc
