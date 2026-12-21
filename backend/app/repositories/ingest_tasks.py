"""保存上传任务与同库活动文件的唯一约束。"""

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel
from pymongo import ReturnDocument

ACTIVE = ("PENDING", "PROCESSING")
MAX_QUEUED = 20


class IngestTask(BaseModel):
    """对调用方公开的任务状态。"""

    task_id: str  # 独立任务标识
    knowledge_base_id: str  # 目标库
    document_id: str  # 本次提交的文档
    filename: str  # 原件显示名称
    status: Literal["PENDING", "PROCESSING", "COMPLETED", "FAILED", "CANCELLED"]
    stage: str  # 当前加工阶段
    error_code: str | None = None  # 安全错误码
    warnings: list[str] = []  # 可降级加工告警
    created_at: datetime  # 提交时间


class IngestTasks:
    def __init__(self, db):
        self.rows = db.rag_demo_ingest_tasks

    def initialize(self):
        self.rows.create_index([("knowledge_base_id", 1), ("active_digest", 1)], unique=True,
                               partialFilterExpression={"active_digest": {"$exists": True}})

    def recover(self, publications):
        """根据发布记录区分已完成和真正中断的任务。"""
        for row in self.rows.find({"status": {"$in": list(ACTIVE)}}):
            if publications.find_one({"task_id": row["_id"], "status": "READY"}):
                self.finish(row["_id"], "COMPLETED", stage="finished")
            else:
                self.finish(row["_id"], "FAILED", error_code="INTERRUPTED")

    def claim(self):
        return self.rows.find_one_and_update(
            {"status": "PENDING"}, {"$set": {"status": "PROCESSING"}},
            sort=[("created_at", 1)], return_document=ReturnDocument.AFTER,
        )

    def add(self, task: IngestTask, digest: str, actor: str, options: dict):
        self.rows.insert_one({
            "_id": task.task_id, **task.model_dump(), "active_digest": digest,
            "submitted_by": actor, "options": options,
        })

    def finish(self, task_id: str, status: str, **details):
        update = {"$set": {"status": status, **details}}
        if status != "COMPLETED":
            update["$unset"] = {"active_digest": ""}
            update["$set"]["cleanup_needed"] = True
        return self.rows.find_one_and_update(
            {"_id": task_id, "status": {"$in": list(ACTIVE)}}, update,
            return_document=ReturnDocument.AFTER,
        )


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
