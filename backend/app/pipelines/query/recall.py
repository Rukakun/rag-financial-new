"""按通道调度召回，同一请求内批量计算查询向量。"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from time import perf_counter

from app.adapters.bge_m3 import BgeEncoder
from app.adapters.search_mcp import web_hits
from app.repositories.query_graph import paths, verified_edges
from app.repositories.query_sources import Hit, publications, vector_hits

from .plan import PlanState


class AccessInterrupted(Exception):
    """权限复核异常必须穿透所有单路降级。"""


class AllFailed(Exception):
    """所有尝试过的证据通道都失败。"""


class Cancelled(Exception):
    """停止请求必须穿透所有单路降级。"""


@dataclass(frozen=True)
class RecallList:
    status: str  # 执行状态
    reason: str | None = None  # 跳过或失败原因
    hits: tuple[Hit, ...] = ()  # 单路去重结果
    elapsed_ms: float = 0  # 实际耗时


def attempt(call, *args, **kwargs):
    start = perf_counter()
    try:
        unique = {}
        for hit in call(*args, **kwargs):
            unique.setdefault(hit.key, hit)
        hits = tuple(replace(hit, rank=i) for i, hit in enumerate(unique.values(), 1))
        result = RecallList("ok", hits=hits) if hits else RecallList("empty", "NO_HITS")
    except (AccessInterrupted, Cancelled):
        raise
    except Exception as error:
        result = RecallList("failed", type(error).__name__)
    return replace(result, elapsed_ms=(perf_counter() - start) * 1000)


def encode(services, kind, texts):
    services.check()
    if kind == "bge_m3":
        encoder = BgeEncoder.configured(services.index.config)
        if not encoder:
            raise ValueError("缺少 BGE 配置")
        return [(encoder.model_id, dense, sparse) for dense, sparse in encoder.encode(texts, check=services.check)]
    model = services.index.config.environment["EMBEDDING_MODEL"]
    return [(model, dense, ()) for dense in services.model.embed(texts)]


def queries(state):
    plan = state["understanding"]
    texts = {"dense.raw": plan.resolved}
    if "dense" in state["options"].channels:
        if plan.rewrite:
            texts["dense.rewrite"] = plan.rewrite
        for i, text in enumerate(plan.expansions, 1):
            texts[f"dense.expand.{i}"] = text
        if plan.hyde:
            texts["dense.hyde"] = plan.hyde
    return texts


def schedule_vectors(pool, jobs, state, rows):
    options, services = state["options"], state["services"]
    texts = queries(state)
    question = state["understanding"].resolved
    hybrid = [row for row in rows if row.index_kind == "bge_m3"]
    batches = {}
    if hybrid and {"dense", "sparse"}.intersection(options.channels):
        batches["bge_m3"] = pool.submit(encode, services, "bge_m3", list(texts.values()))
    if len(rows) != len(hybrid) and "dense" in options.channels:
        batches["legacy_dense"] = pool.submit(encode, services, "legacy_dense", list(texts.values()))

    def run(channel, position, limit):
        selected = rows if channel == "dense" else hybrid
        if not selected:
            return []
        encoded = {kind: batch.result()[position] for kind, batch in batches.items()
                   if channel == "dense" or kind == "bge_m3"}
        return vector_hits(services, selected, channel, encoded, limit)

    if "dense" in options.channels:
        for i, name in enumerate(texts):
            limit = options.top_k.hyde if name == "dense.hyde" else options.top_k.dense
            jobs[name] = pool.submit(attempt, run, "dense", i, limit)
    if hybrid and "sparse" in options.channels:
        jobs["sparse.raw"] = pool.submit(attempt, run, "sparse", 0, options.top_k.sparse)
    if hybrid and "bm25" in options.channels:
        jobs["bm25.raw"] = pool.submit(attempt, vector_hits, services, hybrid, "bm25",
                                        question, options.top_k.bm25)


def retrieve(state: PlanState):
    services, options, plan = state["services"], state["options"], state["understanding"]
    results = {name: RecallList("skipped", "DISABLED") for name in (
        "dense.raw", "dense.rewrite", "dense.hyde", "sparse.raw", "bm25.raw", "graph.path", "web.search")}
    if not plan.rewrite and "dense" in options.channels and options.mode == "smart":
        results["dense.rewrite"] = RecallList("skipped", "NO_DISTINCT_REWRITE")
    if plan.hyde_status == "failed":
        results["dense.hyde"] = RecallList("failed", "GENERATION_FAILED")
    services.check()
    rows = publications(services.index, services.scope, plan.years) if set(options.channels) - {"web"} else []
    jobs = {}
    with ThreadPoolExecutor(max_workers=10) as pool:
        if options.web and "web" in options.channels:
            services.check()
            jobs["web.search"] = pool.submit(attempt, web_hits, services.index.config, plan.resolved,
                                             check=services.check)
        if "graph" in options.channels:
            if plan.entities:
                def graph_hits():
                    edges = verified_edges(services, rows, plan.years)
                    return paths(edges, plan.entities, options.graph_hops, options.top_k.graph)

                jobs["graph.path"] = pool.submit(attempt, graph_hits)
            else:
                results["graph.path"] = RecallList("skipped", "NO_ENTITIES")
        schedule_vectors(pool, jobs, state, rows)
        for channel in ("sparse", "bm25"):
            name = f"{channel}.raw"
            if channel in options.channels and name not in jobs:
                results[name] = RecallList("skipped", "NO_COMPATIBLE_INDEX")
        for name, future in jobs.items():
            results[name] = future.result()
    services.check()
    if jobs and all(results[name].status == "failed" for name in jobs):
        raise AllFailed
    return results
