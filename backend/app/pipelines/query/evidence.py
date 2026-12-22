"""为各子问题保留独立候选，合并同源重叠事实。"""

import re
from itertools import zip_longest

from app.repositories.query_sources import local_hit
from .questions import COUNT, CONDITION, SHARE
from .ranking import select


def same_fact(a, b, question):
    if not a or not b or (a.knowledge_base_id, a.document_id) != (b.knowledge_base_id, b.document_id):
        return False
    if a.table_id or b.table_id:
        return bool(
            a.table_id
            and a.table_id == b.table_id
            and (
                a.row_index == b.row_index
                and a.text == b.text
                or COUNT.search(question)
                and (not a.row_index or not b.row_index)
            )
        )

    def norm(x):
        return re.sub(r"\s+", " ", x.casefold()).strip()

    left, right = norm(a.text), norm(b.text)
    if left == right:
        return a.report_year == b.report_year and a.subject == b.subject
    if SHARE.search(question):
        # 保留年份、指标、比例和主体，忽略同一事实的额外上下文。
        pattern = r"accounted for (?:approximately )?[\d.]+% of [^.\n]{1,90}? in (?:19|20)\d{2}"
        facts = set(re.findall(pattern, left)) & set(re.findall(pattern, right))
        names = {w.lower() for w in re.findall(r"[A-Za-z][A-Za-z0-9-]{2,}", question)}
        left_years = set(re.findall(r"\b(?:19|20)\d{2}\b", left))
        right_years = set(re.findall(r"\b(?:19|20)\d{2}\b", right))
        asked = set(re.findall(r"(?:19|20)\d{2}", question))
        if (left_years & asked) != (right_years & asked):
            return False
        if facts and any(w in left and w in right for w in names):
            return True
    return False


def unique(hits, question, limit=5):
    result = []
    for hit in hits:
        if any(h.key == hit.key or same_fact(h.locator, hit.locator, question) for h in result):
            continue
        result.append(hit)
        if len(result) >= limit:
            break
    return result


def choose(ranking, sources, plan, part):
    """表格计数优先父表，比例优先包含百分数和对应主体的原文。"""
    ordered = select(ranking, sources, plan.entities, limit=20)
    if COUNT.search(part):

        def priority(hit):
            loc = hit.locator
            if not loc or loc.chunk_type != "table":
                return 3
            if loc.subject and loc.subject.lower() in plan.resolved.lower():
                return 0
            if CONDITION.search(part) and CONDITION.search(hit.text + " " + loc.context):
                return 1
            return 2

        ordered.sort(key=priority)
    elif SHARE.search(part):
        ordered.sort(key=lambda h: "%" not in h.text and "％" not in h.text)
    return unique(ordered, part)


def balanced(groups, question):
    rows = (h for group in zip_longest(*groups) for h in group if h is not None)
    return unique(rows, question, max(5, len(groups) * 2))


def expand(services, selected, plan):
    """对行命中补父表，计数问题可用命中文本的相邻表。按版本核对。"""
    clauses = []
    for hit in selected:
        loc = hit.locator
        if not loc or not loc.version_id:
            continue
        scope = dict(task_id=loc.version_id, knowledge_base_id=loc.knowledge_base_id, document_id=loc.document_id)
        if loc.parent_chunk_id and not any(x.locator and x.locator.chunk_id == loc.parent_chunk_id for x in selected):
            clauses.append({**scope, "chunk_id": loc.parent_chunk_id})
        elif COUNT.search(plan.resolved) and loc.chunk_type == "text":
            clauses.append(
                {
                    **scope,
                    "ordinal": {"$in": [hit.ordinal - 1, hit.ordinal + 1]},
                    "page": loc.page,
                    "chunk_type": "table",
                }
            )
    if not clauses:
        return selected
    services.check()
    with services.index.mongo() as db:
        for row in db.rag_demo_txt_chunks.find({"$or": clauses}).limit(6):
            item = local_hit(dict(row, version_id=row["task_id"]), 0)
            if all(h.key != item.key for h in selected):
                selected.append(item)
    services.check()
    return selected
