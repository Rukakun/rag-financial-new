"""按样例候选顺序去重并选取证据。"""

from app.adapters.reranker import rerank
from ..ranking import apply_scores, fuse, passages
from ..evidence import choose, balanced, expand
from ..live_state import LiveState
from ..recall import AccessInterrupted, Cancelled
from ..state import QueryState, QueryUpdate, demo_input, Evidence


def _rank(state, lists, question):
    """保留融合顺序，重排失败时使用原排名。"""
    options, services = state["options"], state["services"]
    ranking, sources = fuse(lists, options.rrf_k)
    status = "skipped"
    if options.rerank and ranking:
        services.check()
        try:
            texts = []
            for row in ranking:
                hit = sources[row.key]
                context = hit.locator.context if hit.locator else ""
                texts.append((context + "\n" + hit.text).strip())
            apply_scores(ranking, rerank(services.index.config, question, texts, check=services.check))
            status = "ok"
        except (AccessInterrupted, Cancelled):
            raise
        except Exception:
            status = "failed"
    return ranking, status, choose(ranking, sources, state["understanding"], question)


def rank(state: LiveState):
    """逐问重排，保留全局融合贡献和每问证据预算。"""
    plan = state["understanding"]
    lists = state["lists"]
    if not plan.subquestions:
        ranking, status, selected = _rank(state, lists, plan.resolved)
    else:
        ranking, _ = fuse(lists, state["options"].rrf_k)
        groups = []
        statuses = []
        for i, part in enumerate(plan.subquestions, 1):
            subset = {key: value for key, value in lists.items() if key.endswith(f".part.{i}")}
            subset.update({k: v for k, v in lists.items() if k.endswith(".subject") and v.hits})
            if not any(r.hits for r in subset.values()):
                subset = lists
            rows, step, items = _rank(state, subset, part)
            groups.append(items)
            statuses.append(step)
            for row in rows:
                current = next((x for x in ranking if x.key == row.key), None)
                if not current:
                    ranking.append(row)
                elif row.rerank_rank and (not current.rerank_rank or current.rerank_rank > row.rerank_rank):
                    current.rerank_rank, current.rerank_score = row.rerank_rank, row.rerank_score
        status = "failed" if "failed" in statuses else statuses[0]
        selected = balanced(groups, plan.resolved)
    selected = expand(state["services"], selected, plan)
    return {"ranking": ranking, "rerank_status": status, "context": passages(selected), "selected": selected}


def process(state: QueryState) -> QueryUpdate:
    """按样例候选顺序去重并选取证据。"""
    unique: dict[tuple[str, int], Evidence] = {}
    for candidate in state["candidates"]:
        unique.setdefault((candidate.document_id, candidate.paragraph), candidate)
    ranked = tuple(unique.values())
    return {"ranked": ranked, "evidence": ranked[:2]}


if __name__ == "__main__":
    print(
        "模拟", process({**demo_input(), "candidates": (Evidence("demo-doc", 1, "青禾银行发行绿色债券。"),)})["ranked"]
    )
