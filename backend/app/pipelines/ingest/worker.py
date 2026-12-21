"""单消费者执行上传任务，在进入下一节点前复核状态和权限。"""

import logging
from dataclasses import replace

from app.repositories.txt_publication import PublicationUncertain, TxtPublication
from app.security.access_scope import ScopeDenied, calculate_scope

from .base import NodeExecutionError
from .graph import run_ingest
from .state import demo_state
from .upload_files import original_path

LOGGER = logging.getLogger(__name__)
STAGES = ("parse", "parse", "parse", "figures", "chunk", "chunk", "embed", "index", "graph", "verify")


class TaskStopped(Exception):
    """任务已取消或提交人已失去管理权限。"""


def consume(app, stop):
    while not stop.is_set():
        try:
            with app.account_lock:
                row = app.ingest_tasks.claim()
            if row:
                process(app, row)
                continue
        except Exception:
            LOGGER.error("入库队列执行异常")
        app.ingest_wakeup.wait(1)
        app.ingest_wakeup.clear()


def checkpoint(app, row, stage):
    task = app.ingest_tasks.rows.find_one({"_id": row["_id"], "status": "PROCESSING"})
    user = app.accounts.find(_id=row["submitted_by"], enabled=True)
    if not task or not user:
        raise TaskStopped
    try:
        calculate_scope(app.permissions, user, "manage", (row["knowledge_base_id"],))
    except ScopeDenied:
        raise TaskStopped from None
    app.ingest_tasks.rows.update_one({"_id": row["_id"]}, {"$set": {"stage": stage}})


def process(app, row):
    state = replace(demo_state(), sample_text="", task_id=row["_id"], filename=row["filename"],
                    knowledge_base_id=row["knowledge_base_id"], document_id=row["document_id"],
                    document_path=original_path(app.upload_root, row["_id"]))
    if not app.txt_services:
        app.ingest_tasks.finish(state.task_id, "FAILED", error_code="INDEX_UNAVAILABLE")
        return
    model, search = app.txt_services
    publication = TxtPublication(search.index)
    staged = False

    def execute(position, node, current):
        nonlocal staged
        with app.account_lock:
            checkpoint(app, row, STAGES[position])
            if position == 9:
                result = node(current)
                app.ingest_tasks.finish(state.task_id, "COMPLETED", stage="finished")
                return result
        staged = staged or position == 7
        return node(current)

    try:
        run_ingest(state, model=model, publication=publication, execute=execute)
    except TaskStopped:
        app.ingest_tasks.finish(state.task_id, "FAILED", error_code="ACCESS_REVOKED")
        cleanup_staging(publication, state, staged)
    except Exception as error:
        cause = error.__cause__ if isinstance(error, NodeExecutionError) else error
        if isinstance(cause, PublicationUncertain):
            LOGGER.error("发布结果不明确 task_id=%s", state.task_id)
            return
        if app.permissions.publications.find_one({"task_id": state.task_id, "status": "READY"}):
            app.ingest_tasks.finish(state.task_id, "COMPLETED", stage="finished")
            return
        code = "INVALID_DOCUMENT" if isinstance(cause, (UnicodeError, ValueError)) and not staged else "INGEST_FAILED"
        app.ingest_tasks.finish(state.task_id, "FAILED", error_code=code)
        cleanup_staging(publication, state, staged)


def cleanup_staging(publication, state, staged):
    if staged:
        try:
            publication.index.drop_staging(state)
        except Exception:
            LOGGER.error("暂存清理失败 task_id=%s", state.task_id)
