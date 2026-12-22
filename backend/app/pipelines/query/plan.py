"""真实问答和实验共用的请求参数与查询计划。"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field

from app.adapters.ingest_model import IngestModel
from app.adapters.query_model import MeteredModel
from app.repositories.conversations import Turn
from app.repositories.txt_index import TxtIndex
from app.security.access_scope import AccessScope


class Limits(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    dense: int = Field(15, ge=1, le=100)
    sparse: int = Field(15, ge=1, le=100)
    bm25: int = Field(15, ge=1, le=100)
    graph: int = Field(10, ge=1, le=100)
    hyde: int = Field(10, ge=1, le=100)


class Options(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    mode: Literal["fast", "smart"] = "smart"
    channels: list[Literal["dense", "sparse", "bm25", "graph", "web"]] = Field(
        default=["dense", "sparse", "bm25", "graph"], min_length=1)
    web: bool = False
    hyde: Literal["auto", "on", "off"] = "auto"
    rerank: bool = True
    graph_hops: Literal[1, 2] | None = None
    top_k: Limits = Limits()
    rrf_k: int = Field(60, ge=1, le=1000)


class Understanding(BaseModel):
    intent: Literal["CHAT", "KNOWLEDGE", "ANALYSIS"]  # 主意图
    resolved: str = ""  # 指代补全
    rewrite: str = ""  # 单条独立改写
    entities: list[str] = []  # 查询实体
    years: list[int] = []  # 明确年份
    subquestions: list[str] = []  # 逐项作答的指标
    expansions: list[str] = []  # 分析子问题
    clarify: bool = False  # 需要澄清
    conceptual: bool = False  # 适合假设文档
    hyde: str = ""  # 仅检索使用
    hyde_status: str = "skipped"  # 生成状态
    degraded: bool = False  # 理解异常


@dataclass(frozen=True, repr=False)
class Services:
    scope: AccessScope  # 本轮可见范围
    check: Callable[[], None]  # 实时复核
    index: TxtIndex  # 数据源
    model: IngestModel | MeteredModel  # 模型接口，流式问答使用带用量计量的转发
    graph_enabled: Callable[[str], bool]  # 库开关


class PlanState(TypedDict):
    question: str  # 原始问题
    options: Options  # 本次选项
    services: Services  # 后端注入
    experiment: bool  # 实验在排序后结束
    history: tuple[Turn, ...]  # 本人最近三轮有效记忆，实验为空
    understanding: Understanding  # A、B 产物
    node_ms: dict[str, float]  # 各节点墙钟时间
