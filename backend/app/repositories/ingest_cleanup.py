"""按发布范围隐藏文档，并清理该任务独占的持久化产物。"""

from dataclasses import replace

from app.pipelines.ingest.state import demo_state
from app.pipelines.ingest.upload_files import original_path

from .txt_relations import TxtRelations


def mark_document(app, row, actor_id):
    """阻断读路径后取消等待或处理中的写入。"""
    fields = {key: row[key] for key in ("knowledge_base_id", "document_id", "task_id", "filename")}
    key = {"kb": fields["knowledge_base_id"], "doc": fields["document_id"]}
    task = app.ingest_tasks.rows.find_one({"_id": fields["task_id"]}) or {}
    app.db.rag_demo_deletions.update_one({"_id": key}, {"$setOnInsert": {
        **fields, "actor_id": actor_id, "status": "DELETING",
        "graph": bool(row.get("graph_ready") or row.get("relation_count") or
                      task.get("options", {}).get("graph_scope", "off") != "off"),
        "indexed": bool("vector_collection" in row or task.get("stage") in {"index", "graph", "verify", "finished"}),
    }}, upsert=True)
    tombstone = app.db.rag_demo_deletions.find_one({"_id": key})
    revoke_document(app, tombstone)
    return tombstone


def revoke_document(app, tombstone):
    """补齐中断的撤销步骤，允许从已写入的删除记录继续。"""
    if tombstone["status"] == "DELETED":
        return
    app.permissions.publications.update_one({"_id": tombstone["_id"], "status": "READY"},
                                           {"$set": {"status": "DELETING"}})
    app.ingest_tasks.finish(tombstone["task_id"], "CANCELLED")


def purge_document(app, row):
    """调用方已等待当前入库写操作退出，可重复清理同一范围。"""
    if row["status"] == "DELETED":
        return
    state = replace(demo_state(), **{key: row[key] for key in
                    ("task_id", "knowledge_base_id", "document_id", "filename")})
    task_id = state.task_id
    if row["indexed"]:
        if not app.txt_services:
            raise RuntimeError("缺少清理索引的配置")
        _, search = app.txt_services
        index = search.index
        index.drop_staging(state)
        if row["graph"]:
            TxtRelations(index.config).drop_staging(state)
    others = {"knowledge_base_id":state.knowledge_base_id,"document_id":state.document_id,
              "_id":{"$ne":task_id}}
    for other in app.ingest_tasks.rows.find(others):
        previous = replace(state,task_id=other["_id"])
        if row["indexed"]:
            index.drop_staging(previous)
        remove_local(app.upload_root,previous.task_id,state.filename)
        app.db.rag_demo_publication_history.delete_one({"_id":previous.task_id})
        app.ingest_tasks.rows.delete_one({"_id":previous.task_id})
    remove_local(app.upload_root, task_id, state.filename)
    app.permissions.publications.delete_one({"_id": row["_id"], "task_id": task_id, "status": "DELETING"})
    app.permissions.rules.delete_one({"_id": row["_id"]})
    app.ingest_tasks.rows.delete_one({"_id": task_id})
    app.db.rag_demo_deletions.update_one({"_id": row["_id"]}, {"$set": {"status": "DELETED"}})


def clean_unpublished(app):
    """清理失败、取消和重启中断任务的产物，保留可查询状态。"""
    import logging

    for row in app.ingest_tasks.rows.find({"cleanup_needed": True}):
        state = replace(demo_state(), task_id=row["task_id"], knowledge_base_id=row["knowledge_base_id"],
                        document_id=row["document_id"], filename=row["filename"])
        try:
            if app.permissions.publications.find_one({"task_id": state.task_id, "status": "READY"}):
                continue
            if row["stage"] in {"index", "graph", "verify", "finished"}:
                if not app.txt_services:
                    continue
                _, search = app.txt_services
                search.index.drop_staging(state)
                if row["options"].get("graph_scope", "off") != "off":
                    TxtRelations(search.index.config).drop_staging(state)
            remove_local(app.upload_root, state.task_id, state.filename)
            app.ingest_tasks.rows.update_one({"_id": state.task_id}, {"$unset": {"cleanup_needed": ""}})
        except Exception as error:
            logging.getLogger(__name__).error("未发布任务清理失败 task_id=%s error=%s",
                                             state.task_id, type(error).__name__)


def remove_local(root, task_id, filename):
    """仅移除当前任务的原件及服务端命名的图片。"""
    original = original_path(root, task_id, filename)
    original.unlink(missing_ok=True)
    assets = original.with_suffix(".assets")
    if assets.is_symlink():
        assets.unlink()
        return
    if assets.is_dir():
        for image in assets.iterdir():
            if image.suffix == ".png" and len(image.stem) == 32:
                image.unlink()
        assets.rmdir()
