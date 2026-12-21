"""单消费者执行上传任务，在进入下一节点前复核状态和权限。"""

import logging
from dataclasses import replace
from pathlib import Path

from app.adapters import mineru

from app.repositories.txt_publication import PublicationUncertain, TxtPublication
from app.repositories.txt_relations import TxtRelations
from app.security.access_scope import ScopeDenied, calculate_scope

from .base import NodeExecutionError
from .describe_assets import capture_pdf_figures
from .graph import run_ingest
from .graph_selection import parse_selection
from .nodes.j_verify_and_publish import GraphVerificationFailed
from .parse_sources import ParserError
from .state import demo_state
from .upload_files import figure_path, original_path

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
                    document_path=original_path(app.upload_root, row["_id"], row["filename"]),
                    parser=row["options"].get("parser", "auto"))
    if not app.txt_services:
        app.ingest_tasks.finish(state.task_id, "FAILED", error_code="INDEX_UNAVAILABLE")
        return
    model, search = app.txt_services
    config = search.index.config
    token = config.environment.get("MINERU_API_TOKEN") or config.environment.get("MINERU_TOKEN")
    root = config.environment.get("MINERU_OFFLINE_ROOT")

    def require_stage_access(stage):
        with app.account_lock:
            checkpoint(app, row, stage)

    def parse_remote(path):
        try:
            return mineru.extract(path, state.task_id, token, config.timeout_seconds, lambda: require_stage_access("parse"))
        except TaskStopped:
            raise
        except TimeoutError as error:
            raise ParserError("PARSER_TIMEOUT") from error
        except Exception as error:
            raise ParserError("PARSER_FAILED") from error

    state = replace(state, mineru_root=Path(root) if root else None, parse_pdf_remote=parse_remote if token else None)
    publication = TxtPublication(search.index)
    state, relations = configure_graph(app, row, state, config, require_stage_access)
    staged = False

    def execute(position, node, current):
        nonlocal staged
        with app.account_lock:
            checkpoint(app, row, STAGES[position])
            if position == 3 and current.document_path.suffix.lower() == ".pdf":
                source = current
                current = replace(source, capture_figures=lambda: capture_pdf_figures(
                    app, source, model, lambda: require_stage_access("figures"),
                ))
            if position == 9:
                if any(not figure_path(app.upload_root, state.task_id, item.asset_id).is_file()
                       for item in current.figure_descriptions if item.asset_id):
                    raise ValueError("原图未能回读")
                if current.graph_ready and not graph_enabled(app, state.knowledge_base_id):
                    current = disable_graph(current, relations)
                try:
                    result = node(current)
                except NodeExecutionError as error:
                    if not isinstance(error.__cause__, GraphVerificationFailed) or relations is None:
                        raise
                    result = node(disable_graph(current, relations))
                app.ingest_tasks.finish(state.task_id, "COMPLETED", stage="finished", warnings=list(result.warnings))
                return result
        staged = staged or position == 7
        if position == 8 and relations is not None:
            try:
                return node(current)
            except NodeExecutionError as error:
                if isinstance(error.__cause__, TaskStopped):
                    raise
                return disable_graph(current, relations)
        return node(current)

    try:
        run_ingest(state, model=model, publication=publication, relations=relations, execute=execute)
    except TaskStopped:
        app.ingest_tasks.finish(state.task_id, "FAILED", error_code="ACCESS_REVOKED")
        cleanup_staging(publication, state, staged, relations)
    except Exception as error:
        cause = error.__cause__ if isinstance(error, NodeExecutionError) else error
        LOGGER.error("入库失败 task_id=%s node=%s error=%s", state.task_id,
                     error.node_name if isinstance(error, NodeExecutionError) else "worker", type(cause).__name__)
        if isinstance(cause, PublicationUncertain):
            LOGGER.error("发布结果不明确 task_id=%s", state.task_id)
            return
        if app.permissions.publications.find_one({"task_id": state.task_id, "status": "READY"}):
            app.ingest_tasks.finish(state.task_id, "COMPLETED", stage="finished")
            return
        code = "INVALID_DOCUMENT" if isinstance(cause, (UnicodeError, ValueError)) and not staged else "INGEST_FAILED"
        if isinstance(cause, ParserError):
            code = str(cause)
        if isinstance(cause, TaskStopped):
            code = "ACCESS_REVOKED"
        app.ingest_tasks.finish(state.task_id, "FAILED", error_code=code)
        cleanup_staging(publication, state, staged, relations)


def graph_enabled(app, kb_id):
    return app.permissions.libraries.find_one({"_id": kb_id, "graph_enabled": True}) is not None


def configure_graph(app, row, state, config, require_access):
    options = row["options"]
    selected = parse_selection(options.get("graph_scope", "off"), options.get("graph_sections", ""),
                               options.get("graph_pages", ""), is_pdf=state.document_path.suffix == ".pdf")
    if selected is None:
        return state, None

    def require_graph_access():
        require_access("graph")
        if not graph_enabled(app, state.knowledge_base_id):
            raise ValueError("该库已关闭图谱")

    try:
        repository = TxtRelations(config)
    except ValueError:
        return replace(state, warnings=(*state.warnings, "GRAPH_UNAVAILABLE")), None
    return replace(state, choose_graph_chunks=selected.select, require_graph_access=require_graph_access), repository


def disable_graph(state, relations):
    try:
        relations.drop_staging(state)
    except Exception:
        LOGGER.error("图谱暂存清理失败 task_id=%s", state.task_id)
    return replace(state, graph_ready=False, relations=(), warnings=(*state.warnings, "GRAPH_FAILED"))


def cleanup_staging(publication, state, staged, relations):
    if relations is not None:
        disable_graph(state, relations)
    if staged:
        try:
            publication.index.drop_staging(state)
        except Exception:
            LOGGER.error("暂存清理失败 task_id=%s", state.task_id)
