"""按独立列表做倒数排名融合，保留原序、贡献和最终证据键。"""

from dataclasses import dataclass, field
from math import isfinite

from app.repositories.query_sources import Hit


@dataclass
class Ranked:
    key: str  # 来源键
    contributions: dict[str, float] = field(default_factory=dict)  # 每路 RRF 贡献
    fused_rank: int = 0  # 原始融合位置
    fused_score: float = 0  # 融合分
    rerank_rank: int | None = None  # 重排位置
    rerank_score: float | None = None  # 重排分


@dataclass
class Passage:
    text: str  # 合并正文
    keys: list[str]  # 对应的原始切片


def fuse(lists, k):
    rows = {}
    sources = {}
    for name, result in lists.items():
        seen = set()
        for hit in result.hits:
            if hit.key in seen:
                continue
            seen.add(hit.key)
            sources.setdefault(hit.key, hit)
            row = rows.setdefault(hit.key, Ranked(hit.key))
            row.contributions[name] = 1 / (k + len(seen))
            row.fused_score = sum(row.contributions.values())
    ranking = sorted(rows.values(), key=lambda r: (-r.fused_score, -max(r.contributions.values()), r.key))[:20]
    for position, row in enumerate(ranking, 1):
        row.fused_rank = position
    return ranking, sources


def apply_scores(ranking, scores):
    """整批校验通过后才写入重排结果。"""
    if len(scores) != len(ranking) or {i for i, _ in scores} != set(range(len(ranking))):
        raise ValueError("重排位置不完整")
    if any(type(i) is not int or type(score) not in (int, float) or not isfinite(score) for i, score in scores):
        raise ValueError("非法重排值")
    for position, (index, score) in enumerate(scores, 1):
        ranking[index].rerank_rank = position
        ranking[index].rerank_score = score


def select(ranking, sources, entities,limit=5) -> list[Hit]:
    """优先保留各主体排名最高的来源，再按排序补齐。"""
    ordered = sorted(ranking, key=lambda row: row.rerank_rank or row.fused_rank)
    hits = [sources[row.key] for row in ordered]
    preferred = set()
    for entity in entities:
        match = next((hit for hit in hits if entity in hit.text), None)
        if match:
            preferred.add(match.key)
    return sorted(hits, key=lambda hit: hit.key not in preferred)[:limit]


def passages(selected):
    """按同库同文档的连续切片合并，保留每条原文的键。"""
    remaining = list(selected)
    result = []
    while remaining:
        first = remaining.pop(0)
        group = [first]
        if first.locator and not first.locator.asset_id:
            for direction in (-1, 1):
                current = first
                while neighbor := adjacent(remaining, current, direction):
                    group.append(neighbor)
                    remaining.remove(neighbor)
                    current = neighbor
        group.sort(key=lambda hit: hit.ordinal)
        text = "\n".join(dict.fromkeys(hit.text for hit in group))
        result.append(Passage(text, [hit.key for hit in group]))
    return result


def adjacent(remaining, hit, direction):
    for other in remaining:
        if other.locator and not other.locator.asset_id and other.ordinal == hit.ordinal + direction:
            if (other.locator.document_id == hit.locator.document_id
                    and other.locator.knowledge_base_id == hit.locator.knowledge_base_id
                    and other.locator.section == hit.locator.section):
                return other
