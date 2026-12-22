"""真实 TXT 问答，模型选择摘录，服务端校验引用。"""

import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from app.adapters.ingest_model import IngestModel
from app.config import PROJECT_ROOT
from app.repositories.txt_search import TxtEvidence, TxtSearch

NO_EVIDENCE = "当前可用资料中缺少支持该问题的证据。"
YEAR = re.compile(r"(?<![0-9])(?:19|20)[0-9]{2}(?![0-9])")


@dataclass(frozen=True)
class TxtAnswer:
    """回答正文及按编号排列的出处。"""

    answer: str  # 摘录或缺证据提示
    citations: tuple[TxtEvidence, ...] = ()  # 第一个出处对应 [1]


def build_answer(question: str, evidence: tuple[TxtEvidence, ...], matches: list) -> TxtAnswer:
    """只接受来源编号有效、原文一致且含所问年度的摘录。"""
    if not isinstance(matches, list) or len(matches) > len(evidence):
        raise ValueError("模型引用结构无效")
    years = set(YEAR.findall(question))
    citations, lines = [], []
    for match in matches:
        index, first, last = match["source"], match["first"], match["last"]
        if type(index) is not int or not 1 <= index <= len(evidence):
            raise ValueError("模型引用编号无效")
        item = evidence[index - 1]
        source_lines = item.text.splitlines()
        if type(first) is not int or type(last) is not int or not 1 <= first <= last <= len(source_lines):
            raise ValueError("模型选择的原文行号无效")
        quote = "\n".join(source_lines[first - 1:last]).strip()
        if not quote or not years.issubset(YEAR.findall(quote)):
            continue
        if item not in citations:
            citations.append(item)
        lines.append(f"{quote} [{citations.index(item) + 1}]")
    return TxtAnswer("\n\n".join(lines) or NO_EVIDENCE, tuple(citations))


def answer_txt(question: str, scope: Mapping[str, frozenset[str] | None],
               model: IngestModel, search: TxtSearch, *,
               require_access: Callable[[], None] | None = None) -> TxtAnswer:
    """在给定范围召回证据后请求模型选择原文。"""
    if not any(docs is None or docs for docs in scope.values()):
        return TxtAnswer(NO_EVIDENCE)
    if require_access is not None:
        require_access()
    [vector] = model.embed([question])
    search_question = getattr(search, "search_question", None)
    if search_question is not None:
        evidence = search_question(scope, vector, question, require_access)
    else:
        evidence = search.search(scope, vector, require_access=require_access)
    if not evidence:
        return TxtAnswer(NO_EVIDENCE)
    for item in evidence:
        docs = scope.get(item.knowledge_base_id, frozenset())
        if docs is not None and item.document_id not in docs:
            raise ValueError("召回结果超出访问范围")
    return select_answer(question, evidence, model, require_access)


def select_answer(question, evidence, model, require_access):
    """从已复核的原文中选择行号，复用相同的引用校验。"""
    if not evidence:
        return TxtAnswer(NO_EVIDENCE)
    prompt = (PROJECT_ROOT / "prompts/query/select_txt_evidence.txt").read_text(encoding="utf-8")
    sources = [
        {"source": n, "lines": {i: line for i, line in enumerate(item.text.splitlines(), 1)}}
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
