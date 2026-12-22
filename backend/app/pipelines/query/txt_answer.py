"""真实 TXT 问答，模型选择摘录，服务端逐条校验引用。"""

import json
import logging
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from app.adapters.ingest_model import IngestModel
from app.config import PROJECT_ROOT
from app.repositories.query_sources import Hit
from app.repositories.txt_search import TxtEvidence, TxtSearch

from .answer_text import gap_note, refusal

LOGGER = logging.getLogger(__name__)
YEAR = re.compile(r"(?<![0-9])(?:19|20)[0-9]{2}(?![0-9])")


@dataclass(frozen=True)
class TxtAnswer:
    """回答正文、按编号排列的出处、回答类型与缺失项。"""

    answer: str  # 摘录、缺口说明或拒答提示
    citations: tuple[TxtEvidence | Hit, ...] = ()  # 本地出处或网页，第一个对应 [1]
    kind: str = "EVIDENCE"  # 有据、部分有据、拒答、澄清或闲聊
    missing: tuple[str, ...] = ()  # 未获证据支持的所问年份


def asked_years(question: str) -> tuple[str, ...]:
    """按升序去重问题中的年份，用于缺口说明。"""
    return tuple(sorted(set(YEAR.findall(question))))


def _quote(evidence: tuple[TxtEvidence | Hit, ...], match) -> tuple[TxtEvidence | Hit, str] | None:
    """校验单条引用编号与行号，无效时告警并跳过，日志不写原文。"""
    if not isinstance(match, Mapping):
        LOGGER.warning("stage=select_evidence reason=invalid_match")
        return None
    index, first, last = match.get("source"), match.get("first"), match.get("last")
    if type(index) is not int or type(first) is not int or type(last) is not int:
        LOGGER.warning("stage=select_evidence reason=invalid_reference")
        return None
    if not 1 <= index <= len(evidence):
        LOGGER.warning("stage=select_evidence reason=source_out_of_range")
        return None
    item = evidence[index - 1]
    lines = item.text.splitlines()
    if not 1 <= first <= last <= len(lines):
        LOGGER.warning("stage=select_evidence reason=line_out_of_range")
        return None
    quote = "\n".join(lines[first - 1:last]).strip()
    if not quote:
        LOGGER.warning("stage=select_evidence reason=empty_quote")
        return None
    return item, quote


def build_answer(question: str, evidence: tuple[TxtEvidence | Hit, ...], matches: list) -> TxtAnswer:
    """逐条校验摘录，只保留覆盖所问年份的原文，并说明缺口。"""
    if not isinstance(matches, list) or len(matches) > len(evidence):
        raise ValueError("模型引用结构无效")
    asked = set(asked_years(question))
    citations: list[TxtEvidence | Hit] = []
    paragraphs, covered = [], set()
    for match in matches:
        checked = _quote(evidence, match)
        if checked is None:
            continue
        item, quote = checked
        found = set(YEAR.findall(quote)) & asked
        if asked and not found and isinstance(item,TxtEvidence) and not YEAR.search(quote):
            found = asked & {str(item.report_year)}
        if asked and not found:
            continue
        if isinstance(item,TxtEvidence):
            from .evidence import same_fact
            if any(isinstance(c,TxtEvidence) and c!=item and same_fact(item,c,question) for c in citations):
                continue
        if item in citations and any(p==f"{quote} [{citations.index(item)+1}]" for p in paragraphs):
            continue
        if item not in citations:
            citations.append(item)
        paragraphs.append(f"{quote} [{citations.index(item) + 1}]")
        covered |= found
    missing = tuple(sorted(asked - covered))
    if not paragraphs:
        return TxtAnswer(refusal(missing), (), "NO_EVIDENCE", missing)
    text = "\n\n".join(paragraphs)
    if missing:
        return TxtAnswer(f"{text}\n\n{gap_note(missing)}", tuple(citations), "PARTIAL", missing)
    return TxtAnswer(text, tuple(citations), "EVIDENCE", ())


def _refused(question: str) -> TxtAnswer:
    """检索正常但没有可用依据时，说明缺失项。"""
    missing = asked_years(question)
    return TxtAnswer(refusal(missing), (), "NO_EVIDENCE", missing)


def answer_txt(question: str, scope: Mapping[str, frozenset[str] | None],
               model: IngestModel, search: TxtSearch, *,
               require_access: Callable[[], None] | None = None) -> TxtAnswer:
    """在给定范围召回证据后请求模型选择原文。"""
    if not any(docs is None or docs for docs in scope.values()):
        return _refused(question)
    if require_access is not None:
        require_access()
    from functools import cache
    @cache
    def legacy_vector():
        if require_access:
            require_access()
        [encoded]=model.embed([question])
        return encoded
    vector=legacy_vector if isinstance(search,TxtSearch) else legacy_vector()
    search_question = getattr(search, "search_question", None)
    if search_question is not None:
        evidence = search_question(scope, vector, question, require_access)
    else:
        evidence = search.search(scope, vector, require_access=require_access)
    if not evidence:
        return _refused(question)
    for item in evidence:
        docs = scope.get(item.knowledge_base_id, frozenset())
        if docs is not None and item.document_id not in docs:
            raise ValueError("召回结果超出访问范围")
    return select_answer(question, evidence, model, require_access)


def select_answer(question, evidence, model, require_access):
    """从已复核的原文中选择行号，复用相同的引用校验。"""
    if not evidence:
        return _refused(question)
    prompt = (PROJECT_ROOT / "prompts/query/select_txt_evidence.txt").read_text(encoding="utf-8")
    sources = [
        {"source": n, "report_year":getattr(item,"report_year",None),
         "header":getattr(item,"context",""), "lines": {i: line for i, line in enumerate(item.text.splitlines(), 1)}}
        for n, item in enumerate(evidence, 1)
    ]
    if require_access is not None:
        require_access()
    response = model.request("chat/completions", "LLM_DEFAULT_MODEL", {
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": json.dumps({"question": question, "sources": sources}, ensure_ascii=False)},
        ],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    })
    return build_answer(question, evidence, json.loads(response["choices"][0]["message"]["content"])["matches"])
