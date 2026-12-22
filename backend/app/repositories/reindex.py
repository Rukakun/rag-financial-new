"""对已授权发布创建独立重建任务，复用 PDF 解析物，原版本保持可读。"""

from dataclasses import replace
from itertools import groupby
from shutil import copyfile
from uuid import uuid4

from app.pipelines.ingest.chunking import normalize
from app.pipelines.ingest.document_metadata import resolve_metadata
from app.pipelines.ingest.state import ContentBlock, FigureDescription
from app.pipelines.ingest.tables import Table
from app.pipelines.ingest.upload_files import figure_path, original_path

from .ingest_tasks import ACTIVE, MAX_QUEUED, IngestTask, utc_now


def enqueue_rebuild(app, publication, actor, corrections):
    """在账号锁内调用，仅对当前版本排队，禁止修改其他文档的任务。"""
    old = publication["task_id"]
    tasks = app.ingest_tasks.rows
    original = tasks.find_one({"_id": old, "status": "COMPLETED"})
    if (
        not original
        or publication.get("graph_ready")
        or publication.get("relation_count")
        or tasks.find_one({"replaces": old, "status": {"$in": list(ACTIVE)}})
        or tasks.count_documents({"status": {"$in": list(ACTIVE)}}) >= MAX_QUEUED
    ):
        raise ValueError("暂时无法重建")
    task = IngestTask(
        task_id=uuid4().hex,
        created_at=utc_now(),
        stage="queued",
        status="PENDING",
        **{k: publication[k] for k in ("document_id", "knowledge_base_id", "filename")},
    )
    options = {**original["options"], **corrections, "graph_scope": "off"}
    tasks.insert_one(
        {
            "_id": task.task_id,
            **task.model_dump(exclude={"elapsed_ms"}),
            "submitted_by": actor,
            "options": options,
            "replaces": old,
        }
    )
    return task


def copy_original(app, state):
    path = original_path(app.upload_root, state.replaces, state.filename)
    copyfile(path, state.document_path)


def legacy_blocks(rows):
    """旧版按段落、偏移无重叠切分。按序还原被切开的 HTML 表。"""
    for number, (_, group) in enumerate(groupby(rows, key=lambda row: row["paragraph"]), 1):
        parts = list(group)
        first = parts[0]
        text = "".join(part["text"] for part in parts)
        yield normalize(
            ContentBlock(
                number, text, first["start_line"], parts[-1]["end_line"], first.get("page"), first.get("section")
            )
        )


def reuse_pdf(app, state):
    query = {"task_id": state.replaces, "knowledge_base_id": state.knowledge_base_id, "document_id": state.document_id}
    chunks = list(app.db.rag_demo_txt_chunks.find(query).sort("ordinal", 1).batch_size(100))
    blocks = []
    for row in app.db.rag_demo_source_blocks.find(query).sort("paragraph", 1).batch_size(100):
        data = {k: row[k] for k in ContentBlock.__dataclass_fields__ if k in row}
        if row.get("table"):
            data["table"] = Table(**row["table"])
        blocks.append(ContentBlock(**data))
    if not blocks:
        blocks = list(legacy_blocks(row for row in chunks if not row.get("asset_id")))
    if not blocks:
        raise ValueError("缺少可复用的原文")
    figures = []
    for row in chunks:
        asset = row.get("asset_id")
        if asset:
            path = figure_path(app.upload_root, state.task_id, asset)
            path.parent.mkdir(exist_ok=True)
            copyfile(figure_path(app.upload_root, state.replaces, asset), path)
            description = row.get("search_text", "").partition("图表模型说明：")[2]
            figures.append(
                FigureDescription(
                    len(blocks) + len(figures) + 1,
                    description,
                    asset,
                    row.get("page"),
                    row["text"],
                    row.get("figure_kind"),
                    row.get("figure_title"),
                )
            )
    state = replace(state, blocks=tuple(blocks), capture_figures=lambda: (tuple(figures), ()))
    return replace(state, metadata=resolve_metadata(state))
