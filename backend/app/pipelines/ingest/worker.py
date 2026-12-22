"""单消费者执行上传任务，在进入下一节点前复核状态和权限。"""

import logging
from dataclasses import replace
from pathlib import Path

from app.adapters import mineru

from app.repositories.reindex import copy_original, reuse_pdf
from app.repositories.ingest_cleanup import clean_unpublished
from app.repositories.txt_publication import PublicationUncertain, TxtPublication
from app.repositories.txt_relations import TxtRelations
from app.security.access_scope import ScopeDenied, calculate_scope

from .base import NodeExecutionError
from .describe_assets import capture_pdf_figures
from .document_metadata import DocumentMetadata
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
            with app.ingest_write_lock:
                with app.account_lock:
                    row = app.ingest_tasks.claim()
                if row:
                    try:
                        process(app, row)
                    except Exception as error:
                        record_failure(app, row["_id"], error)
                clean_unpublished(app)
                if row:
                    continue
        except Exception:
            LOGGER.error("入库队列执行异常")
        app.ingest_wakeup.wait(1)
        app.ingest_wakeup.clear()


def checkpoint(app, row, stage):
    task = app.ingest_tasks.rows.find_one({"_id": row["_id"], "status": "PROCESSING"})
    user = app.accounts.find(_id=row["submitted_by"], enabled=True)
    key = {"kb": row["knowledge_base_id"], "doc": row["document_id"]}
    if not task or not user or app.permissions.deletions.find_one({"_id": key}, {"_id": 1}):
        raise TaskStopped
    try:
        scope = calculate_scope(app.permissions, user, "manage", (row["knowledge_base_id"],))
        if row.get("replaces") and (key["doc"] not in scope.document_ids[key["kb"]] or
            not app.permissions.publications.find_one({"_id":key,"task_id":row["replaces"],"status":"READY"})):
            raise TaskStopped
    except ScopeDenied:
        raise TaskStopped from None
    if task.get("stage")!=stage:
        app.ingest_tasks.rows.update_one({"_id": row["_id"]}, {"$set": {"stage": stage}})


def process(app, row):
    options = row["options"]
    metadata = DocumentMetadata(options.get("company", ""), options.get("year"), options.get("document_type", ""), options.get("ticker",""),tuple(options.get("aliases",())))
    state = replace(demo_state(), sample_text="", task_id=row["_id"], filename=row["filename"],
                    knowledge_base_id=row["knowledge_base_id"], document_id=row["document_id"],
                    document_path=original_path(app.upload_root, row["_id"], row["filename"]),
                    metadata=metadata, replaces=row.get("replaces",""), parser=options.get("parser", "auto"))
    if not app.txt_services:
        app.ingest_tasks.finish(state.task_id, "FAILED", error_code="INDEX_UNAVAILABLE")
        return
    model, search = app.txt_services
    config = search.index.config
    token = config.environment.get("MINERU_API_TOKEN") or config.environment.get("MINERU_TOKEN")
    root = config.environment.get("MINERU_OFFLINE_ROOT")
    max_figures = min(20, max(1, int(config.environment.get("INGEST_MAX_FIGURES") or "5")))

    def require_stage_access(stage):
        with app.account_lock:
            checkpoint(app, row, stage)

    def parse_remote(path):
        try:
            return mineru.extract(path, state.task_id, token, config.timeout_seconds,
                                  lambda: require_stage_access("parse"), max_figures)
        except TaskStopped:
            raise
        except TimeoutError as error:
            raise ParserError("PARSER_TIMEOUT") from error
        except Exception as error:
            raise ParserError("PARSER_FAILED") from error

    state = replace(state, mineru_root=Path(root) if root else None, max_figures=max_figures,
                    parse_pdf_remote=parse_remote if token else None)
    publication = TxtPublication(search.index)
    state, relations = configure_graph(app, row, state, config, require_stage_access)
    def execute(position, node, current):
        with app.account_lock:
            checkpoint(app, row, STAGES[position])
            current = replace(current, require_ingest_access=lambda: require_stage_access(STAGES[position]))
            if position == 3 and not current.replaces and current.document_path.suffix.lower() == ".pdf":
                source = current
                current = replace(source, capture_figures=lambda: capture_pdf_figures(
                    app, source, model, lambda: require_stage_access("figures"),
                ))
        if current.replaces and position == 0:
            copy_original(app,current)
        if current.replaces and position == 1 and current.document_path.suffix.lower() == ".pdf":
            return reuse_pdf(app,current)
        if position == 9:
            # 回读体积较大，在锁外核验，避免阻塞登录、问答和取消。
            publication.verify_indexes(current)
            with app.account_lock:
                checkpoint(app,row,STAGES[position])
                return publish_task(app, node, replace(current,indexes_verified=True), relations)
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
    except Exception as error:
        record_failure(app, state.task_id, error)


def publish_task(app, node, state, relations):
    """在权限与状态锁内确认原图、索引、发布和任务终态。"""
    if any(not figure_path(app.upload_root, state.task_id, item.asset_id).is_file()
           for item in state.figure_descriptions if item.asset_id):
        raise ValueError("原图未能回读")
    if state.graph_ready and not graph_enabled(app, state.knowledge_base_id):
        state = disable_graph(state, relations)
    try:
        result = node(state)
    except NodeExecutionError as error:
        if not isinstance(error.__cause__, GraphVerificationFailed) or relations is None:
            raise
        result = node(disable_graph(state, relations))
    app.ingest_tasks.finish(state.task_id, "COMPLETED", stage="finished", warnings=list(result.warnings))
    return result


def record_failure(app, task_id, error):
    cause = error.__cause__ if isinstance(error, NodeExecutionError) else error
    node_name = error.node_name if isinstance(error, NodeExecutionError) else "worker"
    LOGGER.error("入库失败 task_id=%s node=%s error=%s", task_id, node_name, type(cause).__name__)
    row = app.permissions.publications.find_one({"task_id": task_id, "status": "READY"})
    if row:
        app.ingest_tasks.finish(task_id, "COMPLETED", stage="finished", warnings=row.get("warnings", []))
        return
    code = "INGEST_FAILED"
    if node_name.startswith(("a_", "b_", "c_")) and isinstance(cause, ValueError):
        code = "INVALID_DOCUMENT"
    if node_name.startswith("g_"):
        code = "LOCAL_BGE_UNAVAILABLE"
    if isinstance(cause, ParserError):
        code = str(cause)
    if isinstance(cause, TaskStopped):
        code = "ACCESS_REVOKED"
    if isinstance(cause, PublicationUncertain):
        code = "PUBLICATION_UNCONFIRMED"
    app.ingest_tasks.finish(task_id, "FAILED", error_code=code)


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
