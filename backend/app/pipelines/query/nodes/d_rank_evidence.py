"""按样例候选顺序去重并选取证据。"""

from app.adapters.reranker import rerank
from ..ranking import apply_scores, fuse, passages, select
from ..live_state import LiveState
from ..recall import AccessInterrupted, Cancelled
from ..state import QueryState, QueryUpdate, demo_input, Evidence


def rank(state: LiveState):
    """保留融合顺序，重排失败时使用原排名。"""
    options, services = state["options"], state["services"]
    ranking, sources = fuse(state["lists"], options.rrf_k)
    status = "skipped"
    if options.rerank and ranking:
        services.check()
        try:
            texts = [sources[row.key].text for row in ranking]
            apply_scores(ranking, rerank(services.index.config, state["understanding"].resolved, texts,
                                         check=services.check))
            status = "ok"
        except (AccessInterrupted, Cancelled):
            raise
        except Exception:
            status = "failed"
    selected = select(ranking, sources, state["understanding"].entities)
    return {"ranking": ranking, "rerank_status": status, "context": passages(selected), "selected": selected}


def process(state: QueryState) -> QueryUpdate:
    """按样例候选顺序去重并选取证据。"""
    unique: dict[tuple[str, int], Evidence] = {}
    for candidate in state["candidates"]:
        unique.setdefault((candidate.document_id, candidate.paragraph), candidate)
    ranked = tuple(unique.values())
    return {"ranked": ranked, "evidence": ranked[:2]}


if __name__ == "__main__":
    print("模拟", process({**demo_input(), "candidates": (Evidence("demo-doc", 1, "青禾银行发行绿色债券。"),)})["ranked"])
