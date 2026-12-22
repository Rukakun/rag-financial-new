"""从本人会话中选取可用于指代补全的最近三轮。"""

from app.repositories.conversations import Turn
from app.security.conversation_access import Reviewed

from .answer_text import CITED_KINDS

MAX_MEMORY = 3


def select_memory(turns: list[Turn], kb_ids: tuple[str, ...], reviewed: Reviewed) -> tuple[Turn, ...]:
    """从最新一轮起连续取已完成、有据、来源有效且库集合相同的轮次。

    turns 必须按创建时间倒序。遇到第一个不满足条件的轮次即停止，
    因此失败、停止、澄清、拒答、失权、来源已删除或库集合变化的轮次都会截断记忆。
    """
    wanted = frozenset(kb_ids)
    chosen: list[Turn] = []
    for turn in turns:
        if (turn.status != "COMPLETED" or turn.kind not in CITED_KINDS or turn.id in reviewed.hidden
                or reviewed.removed.get(turn.id) or frozenset(turn.kb_ids) != wanted):
            break
        chosen.append(turn)
        if len(chosen) == MAX_MEMORY:
            break
    return tuple(reversed(chosen))
