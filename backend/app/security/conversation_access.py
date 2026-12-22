"""复核会话轮次的来源是否仍可读，并隐藏失权轮次。"""

from dataclasses import dataclass

from app.repositories.accounts import Account
from app.repositories.conversations import Turn
from app.repositories.permissions import Permissions
from app.security.access_scope import ScopeDenied, calculate_scope

Pair = tuple[str, str]  # 库与文档


@dataclass(frozen=True)
class Reviewed:
    """一次复核的结论。"""

    hidden: frozenset[str]  # 需要整轮隐藏的轮次
    removed: dict[str, frozenset[Pair]]  # 每轮已被删除的来源


def review(permissions: Permissions, user: Account, turns: list[Turn]) -> Reviewed:
    """失权轮次及依赖它的轮次整轮隐藏，仅来源被删除时标记失效。"""
    scopes: dict[tuple[str, ...], dict[str, frozenset[str]] | None] = {}
    hidden: set[str] = set()
    removed: dict[str, frozenset[Pair]] = {}
    for turn in sorted(turns, key=lambda item: (item.created_at, item.id)):
        visible = _visible_documents(permissions, user, turn.kb_ids, scopes)
        if visible is None or hidden.intersection(turn.memory_turn_ids):
            hidden.add(turn.id)
            continue
        pairs = {(item.knowledge_base_id, item.document_id) for item in turn.sources}
        deleted = frozenset(pair for pair in pairs if _is_removed(permissions, pair))
        removed[turn.id] = deleted
        if any(pair not in deleted and pair[1] not in visible.get(pair[0], frozenset()) for pair in pairs):
            hidden.add(turn.id)
    return Reviewed(frozenset(hidden), removed)


def _visible_documents(permissions: Permissions, user: Account, kb_ids: list[str],
                       cache: dict) -> dict[str, frozenset[str]] | None:
    """按本轮选库重新计算范围，库不可见时返回 None。"""
    key = tuple(sorted(kb_ids))
    if key not in cache:
        try:
            cache[key] = calculate_scope(permissions, user, "read", tuple(kb_ids)).document_ids
        except ScopeDenied:
            cache[key] = None
    return cache[key]


def _is_removed(permissions: Permissions, pair: Pair) -> bool:
    """删除记录存在即视为来源失效，不再要求重新授权。"""
    return permissions.deletions.find_one({"_id": {"kb": pair[0], "doc": pair[1]}}, {"_id": 1}) is not None
