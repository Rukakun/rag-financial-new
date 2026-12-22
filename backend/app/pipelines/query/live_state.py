"""在线流程从召回到原文选证的明确产物。"""

from app.repositories.query_sources import Hit

from .plan import PlanState
from .ranking import Passage, Ranked
from .recall import RecallList
from .txt_answer import TxtAnswer


class LiveState(PlanState, total=False):
    lists: dict[str, RecallList]  # 按独立查询命名
    ranking: list[Ranked]  # 按融合排名保存
    rerank_status: str  # 重排成功、跳过或失败
    context: list[Passage]  # 合并后的证据
    selected: list[Hit]  # 可回查原始证据
    answer: TxtAnswer  # 原文选证回答
