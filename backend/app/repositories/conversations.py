"""保存本人会话、轮次及其来源与记忆依赖。"""

from datetime import datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel

from .ingest_tasks import utc_now

DEFAULT_TITLE = "新建对话"
TITLE_LENGTH = 30
TurnStatus = Literal["COMPLETED", "FAILED", "STOPPED", "STREAMING"]
TurnKind = Literal["EVIDENCE", "PARTIAL", "NO_EVIDENCE", "CLARIFY", "CHAT"]


class Source(BaseModel):
    """一轮实际送入模型的本地来源。"""

    knowledge_base_id: str  # 所属库
    document_id: str  # 来源文档
    chunk_id: str  # 来源切片
    filename: str  # 显示名称
    paragraph: int  # 段落号
    start_line: int  # 起始行
    end_line: int  # 结束行
    page: int | None = None  # PDF 物理页
    section: str | None = None  # 完整章节路径
    asset_id: str | None = None  # 可回查原图


class WebSource(BaseModel):
    """网页引用的元数据。"""

    url: str  # 规范化 HTTP(S) 地址
    title: str  # 搜索结果标题
    published_at: str | None = None  # 公开发布日期


class Turn(BaseModel):
    """一轮问答及其依赖，用于历史读取和记忆选取。"""

    id: str  # 轮次标识
    conversation_id: str  # 所属会话
    question: str  # 用户原问题
    answer: str  # 回答正文
    status: TurnStatus  # 生成中、完成、失败或已停止
    kind: TurnKind | None = None  # 回答类型，未完成轮次为空
    kb_ids: list[str]  # 本轮选库
    sources: list[Source]  # 实际送入模型的全部本地来源
    web_sources: list[WebSource] = []  # 被引用的网页
    cited: list[str]  # 回答引用编号对应的来源键
    memory_turn_ids: list[str]  # 本轮使用的记忆轮次
    trace_id: str  # 本轮追踪标识
    created_at: datetime  # 创建时间


class Conversation(BaseModel):
    """本人会话及标题来源。"""

    id: str  # 会话标识
    title: str  # 显示标题
    kb_ids: list[str]  # 创建时的选库
    title_turn_id: str | None = None  # 标题取自哪一轮
    created_at: datetime  # 创建时间
    updated_at: datetime  # 最近更新时间


def source_key(item) -> str:
    """以来源键关联回答引用与送入模型的证据。"""
    return "/".join((item.knowledge_base_id, item.document_id, item.chunk_id))


def _conversation(row: dict) -> Conversation:
    return Conversation.model_validate({**row, "id": row["_id"]})


def _turn(row: dict) -> Turn:
    return Turn.model_validate({**row, "id": row["_id"]})


class Conversations:
    """按用户和会话联合查询，轮次与文档相互独立。"""

    def __init__(self, db):
        self.conversations = db.rag_demo_conversations
        self.turns = db.rag_demo_turns

    def initialize(self) -> None:
        """按本人列表和会话轮次建立索引。"""
        self.conversations.create_index([("user_id", 1), ("updated_at", -1)])
        self.turns.create_index([("conversation_id", 1), ("created_at", -1)])

    def create(self, user_id: str, kb_ids: list[str]) -> Conversation:
        """新建无上下文的会话，标题先为默认名称。"""
        now = utc_now()
        row = {"_id": uuid4().hex, "user_id": user_id, "title": DEFAULT_TITLE, "kb_ids": kb_ids,
               "created_at": now, "updated_at": now}
        self.conversations.insert_one(row)
        return _conversation(row)

    def page(self, user_id: str, offset: int, limit: int) -> tuple[list[Conversation], int]:
        """按最近更新时间倒序返回本人会话。"""
        query = {"user_id": user_id}
        rows = self.conversations.find(query).sort([("updated_at", -1), ("_id", -1)]).skip(offset).limit(limit)
        return [_conversation(row) for row in rows], self.conversations.count_documents(query)

    def find(self, user_id: str, conversation_id: str) -> Conversation | None:
        """非本人会话视为不存在。"""
        row = self.conversations.find_one({"_id": conversation_id, "user_id": user_id})
        return _conversation(row) if row else None

    def turns_of(self, user_id: str, conversation_id: str) -> list[Turn]:
        """按创建时间倒序返回本人会话的全部轮次。"""
        rows = self.turns.find({"conversation_id": conversation_id, "user_id": user_id}).sort(
            [("created_at", -1), ("_id", -1)])
        return [_turn(row) for row in rows]

    def turns_by_ids(self, user_id: str, turn_ids) -> list[Turn]:
        """按标识读取本人轮次，用于复核标题来源和记忆依赖。"""
        rows = self.turns.find({"user_id": user_id, "_id": {"$in": list(turn_ids)}})
        return [_turn(row) for row in rows]

    def add_turn(self, user_id: str, conversation_id: str, fields: dict) -> Turn:
        """写入一轮并刷新会话时间，首次提问截取为标题。"""
        row = {"_id": uuid4().hex, "conversation_id": conversation_id, "user_id": user_id,
               "created_at": utc_now(), **fields}
        self.turns.insert_one(row)
        owner = {"_id": conversation_id, "user_id": user_id}
        self.conversations.update_one({**owner, "title": DEFAULT_TITLE}, {"$set": {
            "title": row["question"][:TITLE_LENGTH], "title_turn_id": row["_id"]}})
        self.conversations.update_one(owner, {"$set": {"updated_at": row["created_at"]}})
        return _turn(row)

    def finish_turn(self, user_id: str, turn_id: str, fields: dict) -> bool:
        """写入本人轮次的终态、回答、来源与引用。"""
        result = self.turns.update_one({"_id": turn_id, "user_id": user_id, "status": "STREAMING"},
                                       {"$set": fields})
        return result.matched_count == 1

    def recover(self) -> None:
        """重启前遗留的生成中轮次转为已停止。"""
        self.turns.update_many({"status": "STREAMING"}, {"$set": {"status": "STOPPED"}})

    def delete(self, user_id: str, conversation_id: str) -> bool:
        """仅清理本人会话及其轮次，不触碰文档。"""
        if not self.conversations.delete_one({"_id": conversation_id, "user_id": user_id}).deleted_count:
            return False
        self.turns.delete_many({"conversation_id": conversation_id, "user_id": user_id})
        return True
