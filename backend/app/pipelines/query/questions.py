"""把原问中的独立指标转成可分配检索预算的子问题。"""

import re

SHARE = re.compile(r"占比|占.*?多少|百分比|比例|占.*?%|percentage|proportion|share of", re.I)
COUNT = re.compile(r"多少[个项种行家条款]|几[个项种行家条款]|数量|行数|总数|how many|number of|多少适应[症证]", re.I)
CONDITION = re.compile(r"适应[症证]|获批疾病|indications?|conditions?", re.I)
TABLE = re.compile(r"表格|按表|表中|报表|\btable\b", re.I)
TERMS = (
    ("净利润", "net income"),
    ("营收", "revenue"),
    ("收入", "revenue"),
    ("适应症", "indications approved condition principal markets"),
    ("占比", "accounted for percent total net revenues"),
    ("资产", "assets"),
    ("负债", "liabilities"),
    ("北美", "North America"),
    ("欧盟", "European Union"),
)


def bilingual(question):
    extra = [en for cn, en in TERMS if cn in question]
    return " ".join(dict.fromkeys([question, *extra]))


def table_question(text):
    return bool(TABLE.search(text) or CONDITION.search(text) or COUNT.search(text))


def decompose(plan):
    text = plan.resolved
    names = list(dict.fromkeys([*plan.entities, *re.findall(r"(?<![A-Za-z])[A-Z][a-zA-Z0-9-]+", text)]))
    prefix = " ".join([*map(str, plan.years), *(n for n in names if not (SHARE.search(n) or CONDITION.search(n)))])
    if SHARE.search(text) and CONDITION.search(text) and COUNT.search(text) and len(plan.subquestions) <= 2:
        # 即使模型把事实查询判成单问，仍为两个不同口径保留独立预算。
        clauses = re.split(r"[，,；;？?。]|以及|并且", text)
        share = next((c for c in clauses if SHARE.search(c) and not CONDITION.search(c)), "收入占比")
        count = next((c for c in clauses if CONDITION.search(c) and not SHARE.search(c)), text)
        if not COUNT.search(count):
            count += " 数量"
        return [
            " ".join([*(term for term in prefix.split() if term not in clause), clause]).strip()
            for clause in (share, count)
        ]
    parts = list(
        dict.fromkeys(
            q.strip()
            for q in plan.subquestions
            if q.strip()
            and len(q) <= 1000
            and set(re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", q)) <= set(map(str, plan.years))
        )
    )
    if len(parts) < 2:
        parts = [
            q.strip()
            for q in re.split(r"[；;？?]\s*|(?:以及|和|及|与)(?=净利润|营收|营业收入|毛利率|总资产)", text)
            if len(q.strip()) >= 2
        ]
        if len(parts) > 1:
            parts = [f"{prefix} {q}".strip() for q in parts]
    return parts[:6] if len(parts) > 1 else []
