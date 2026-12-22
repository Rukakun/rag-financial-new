"""逐问选证与缺口处理，完整表格的行数由服务端核算。"""

import re

from app.repositories.txt_search import TxtEvidence
from .answer_text import NO_EVIDENCE
from .questions import CONDITION, COUNT, SHARE, bilingual
from .txt_answer import TxtAnswer, select_answer, asked_years


def verified_count(services, item, question):
    """仅支持可明确判定的计数口径，绝不把 TopK 条数当表格行数。"""
    if not isinstance(item, TxtEvidence) or item.chunk_type != "table" or item.quality != "ok":
        return None
    years = asked_years(question)
    if years and (len(years) != 1 or str(item.report_year) != years[0]):
        return None
    condition = CONDITION.search(question)
    if condition:
        if not CONDITION.search(item.text) or not item.subject or item.subject.casefold() not in question.casefold():
            return None
        if not re.search(r"approved|获批|批准", item.context, re.I):
            return None
    elif not re.search(r"表格行|数据行|多少行|表中共|table rows", question, re.I):
        return None
    elif not (
        item.subject
        and item.subject.casefold() in question.casefold()
        or item.section
        and item.section.split("/")[-1] in question
    ):
        return None
    services.check()
    scope = dict(task_id=item.version_id, knowledge_base_id=item.knowledge_base_id, document_id=item.document_id)
    with services.index.mongo() as db:
        if not db.rag_demo_txt_publications.find_one({**scope, "status": "READY"}, {"_id": 1}):
            return None
        block = db.rag_demo_source_blocks.find_one({**scope, "paragraph": item.paragraph})
    services.check()
    table = (block or {}).get("table")
    if not table or table["quality"] != "ok" or not table["rows"] or len(table["rows"]) != item.row_count:
        return None
    rows = table["rows"]
    if not all(len(r) == len(table["header"]) and r[0] for r in rows):
        return None
    label = "按表内数据行计，不含表头"
    if condition:
        if len(table["header"]) != 2 or not re.search(r"市场|markets", table["header"][1], re.I):
            return None
        if re.search(r"仅限|儿童|成人|pediatric|日本|中国|美国|加拿大|墨西哥|Japan|China", question, re.I):
            return None
        regions = [
            term
            for expr, term in [("北美|North America", "north america"), ("欧盟|European Union", "european union")]
            if re.search(expr, question, re.I)
        ]
        if regions:
            both = bool(re.search(r"同时|均获|均已|都获|both", question, re.I))
            if re.search(r"各自|分别|各有|仅在|只在", question):
                return None
            rows = [r for r in rows if (all if both else any)(region in r[1].casefold() for region in regions)]
            label += (
                "，两个市场均列出" if both and len(regions) == 2 else "，按所问市场合并" if len(regions) == 2 else ""
            )
    if not rows:
        return None
    name = "适应症" if condition else "数据行"
    return TxtAnswer(f"{item.subject} {name}共 {len(rows)} 项（{label}）[1]", (item,))


def one(part, evidence, services):
    if COUNT.search(part):
        for item in evidence:
            result = verified_count(services, item, part)
            if result:
                return result
        if CONDITION.search(part) or "表格行" in part:
            return TxtAnswer("", kind="NO_EVIDENCE")
    if SHARE.search(part) and not COUNT.search(part):
        evidence = tuple(i for i in evidence if re.search(r"\d\s*[%％]|百分之|\d\s*percent", i.text, re.I))
    return select_answer(part, evidence, services.model, services.check)


def retry(state, part):
    """只补检缺失子问，关闭 HyDE、图谱与联网，仍使用原授权。"""
    from .recall import retrieve, AllFailed
    from .nodes.d_rank_evidence import rank

    options = state.get("options")
    if not options or not (channels := [c for c in options.channels if c in ("dense", "sparse", "bm25")]):
        return []
    plan = state["understanding"].model_copy(
        update={
            "resolved": bilingual(part),
            "subquestions": [],
            "rewrite": "",
            "expansions": [],
            "hyde": "",
            "hyde_status": "skipped",
        }
    )
    options = options.model_copy(update={"channels": channels, "web": False, "rerank": False})
    query = {**state, "understanding": plan, "options": options}
    try:
        query["lists"] = retrieve(query)
    except AllFailed:
        return []
    return rank(query)["selected"]


def complete_answer(state):
    plan = state["understanding"]
    selected = list(state["selected"])
    services = state["services"]
    parts = plan.subquestions or [plan.resolved]
    citations, lines, missing = [], [], []
    for part in parts:
        evidence = tuple(h.locator or h for h in selected if h.locator or h.url)
        answer = one(part, evidence, services)
        if not answer.citations and (plan.subquestions or COUNT.search(part)):
            extra = [h for h in retry(state, part) if all(h.key != x.key for x in selected)]
            if extra:
                selected.extend(extra)
                answer = one(part, tuple(h.locator or h for h in extra), services)
        if not plan.subquestions:
            if not answer.answer:
                answer = TxtAnswer(NO_EVIDENCE + " 未找到可核验的完整表格。", kind="NO_EVIDENCE", missing=(part,))
            return {"answer": answer, "selected": selected}
        if not answer.citations:
            missing.append(part)
            continue
        if answer.missing:
            missing.extend(answer.missing)
        numbers = {}
        for n, item in enumerate(answer.citations, 1):
            if item not in citations:
                citations.append(item)
            numbers[str(n)] = str(citations.index(item) + 1)
        text = re.sub(r"\[(\d+)\]", lambda m: "[" + numbers.get(m[1], m[1]) + "]", answer.answer)
        if SHARE.search(part) and not COUNT.search(part):
            text = f"占比依据　{text}"
        if text not in lines:
            lines.append(text)
    if missing:
        lines.append("缺少可核验的依据，尚未回答「" + "」、「".join(missing) + "」。")
    kind = "NO_EVIDENCE" if not citations else "PARTIAL" if missing else "EVIDENCE"
    return {"answer": TxtAnswer("\n\n".join(lines), tuple(citations), kind, tuple(missing)), "selected": selected}
