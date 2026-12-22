"""管理者上传单文件、查询与取消加工任务。"""

from pathlib import PureWindowsPath
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from pydantic import BaseModel, Field
from app.repositories.reindex import enqueue_rebuild
from starlette.datastructures import UploadFile as MultipartFile
from pymongo.errors import DuplicateKeyError

from app.pipelines.ingest.graph_selection import parse_selection
from app.pipelines.ingest.upload_files import UploadTooLarge, original_path, save_original
from app.repositories.ingest_tasks import ACTIVE, MAX_QUEUED, IngestTask, utc_now
from .auth import Current
from .contracts import ApiError, Identifier, error_responses
from .knowledge_bases import manage_library

router = APIRouter()


class UploadResult(BaseModel):
    duplicate: bool
    document_id: str
    task_id: str


async def check_file_field(request: Request):
    form = await request.form()
    files = [name for name, value in form.multi_items() if isinstance(value, MultipartFile)]
    if files != ["file"]:
        raise ApiError(422, "INVALID_INPUT", "每次须上传一个 file 文件字段。")


@router.post("/knowledge-bases/{kb_id}/documents", status_code=202, dependencies=[Depends(check_file_field)],
             responses={
                 **error_responses(400, 404, 409, 413, 422),
                 200: {"model": UploadResult, "description": "重复文件，返回原文档与任务。"},
                 202: {"model": UploadResult, "description": "新文件已接收并排队。"},
             })
def upload_document(kb_id: Identifier, request: Request, response: Response, identity: Current,
                    file: Annotated[UploadFile, File()], parser: Annotated[str, Form()] = "auto",
                    company: Annotated[str, Form(max_length=128)] = "",
                    year: Annotated[int | None, Form(ge=1900, le=2100)] = None,
                    document_type: Annotated[str, Form(max_length=128)] = "",
                    graph_scope: Annotated[str, Form(max_length=16)] = "off",
                    graph_sections: Annotated[str, Form(max_length=4096)] = "",
                    graph_pages: Annotated[str, Form(max_length=1024)] = ""):
    app = request.app.state
    with app.account_lock:
        manage_library(request, identity, kb_id)
    filename = PureWindowsPath(file.filename or "").name
    if not filename or len(filename) > 255 or not filename.isprintable():
        raise ApiError(422, "INVALID_INPUT", "文件名无效。")
    suffix = PureWindowsPath(filename).suffix.lower()
    allowed = {"auto", "pymupdf", "mineru", "mineru_api"} if suffix == ".pdf" else {"auto"}
    if suffix not in {".txt", ".md", ".markdown", ".json", ".jsonl", ".pdf"} or parser not in allowed:
        raise ApiError(422, "INVALID_INPUT", "文件类型或解析器无效。")
    try:
        selection = parse_selection(graph_scope, graph_sections, graph_pages, is_pdf=suffix == ".pdf")
    except ValueError:
        raise ApiError(422, "INVALID_INPUT", "图谱抽取范围无效。") from None
    task = IngestTask(task_id=uuid4().hex, document_id=uuid4().hex, knowledge_base_id=kb_id,
                      filename=filename, status="PENDING", stage="queued", created_at=utc_now())
    path = original_path(app.upload_root, task.task_id, filename)
    try:
        digest = save_original(file.file, path)
    except UploadTooLarge:
        raise ApiError(413, "FILE_TOO_LARGE", "文件超过大小上限。") from None
    options = {"parser": parser, "company": company, "year": year, "document_type": document_type,
               "graph_scope": graph_scope, "graph_sections": graph_sections, "graph_pages": graph_pages}
    row = None
    try:
        with app.account_lock:
            user, scope = manage_library(request, identity, kb_id)
            if selection and not app.permissions.libraries.find_one({"_id": kb_id, "graph_enabled": True}):
                raise ApiError(422, "INVALID_INPUT", "该库未启用图谱。")
            row = enqueue(app.ingest_tasks, task, digest, user.id, options)
            if row and row["status"] == "COMPLETED" and row["document_id"] in scope.document_ids[kb_id]:
                published=app.permissions.publications.find_one({"knowledge_base_id":kb_id,
                    "document_id":row["document_id"],"status":"READY"})
                if published:
                    row=app.ingest_tasks.rows.find_one({"_id":published["task_id"]}) or row
            if row and row["status"] == "COMPLETED" and row["document_id"] not in scope.document_ids[kb_id]:
                raise ApiError(409, "INVALID_STATE", "当前无法提交该文件。")
    except Exception:
        path.unlink(missing_ok=True)
        raise
    if row:
        path.unlink()
        response.status_code = 200
        task = IngestTask.model_validate(row)
    app.ingest_wakeup.set()
    return {"duplicate": row is not None, "document_id": task.document_id, "task_id": task.task_id}


def enqueue(tasks, task, digest, actor, options):
    """用 Mongo 唯一索引保证跨请求去重。"""
    key = {"knowledge_base_id": task.knowledge_base_id, "active_digest": digest}
    row = tasks.rows.find_one(key)
    if row:
        return row
    if tasks.rows.count_documents({"status": {"$in": list(ACTIVE)}}) >= MAX_QUEUED:
        raise ApiError(503, "QUEUE_FULL", "入库队列已满。")
    try:
        tasks.add(task, digest, actor, options)
    except DuplicateKeyError:
        return tasks.rows.find_one(key)
    return None


def visible_task(request, identity, task_id):
    app = request.app.state
    row = app.ingest_tasks.rows.find_one({"_id": task_id})
    if not row:
        raise ApiError(404, "NOT_FOUND", "资源不可用。")
    kb = row["knowledge_base_id"]
    _, scope = manage_library(request, identity, kb)
    if (row["status"] == "COMPLETED" or row.get("replaces")) and row["document_id"] not in scope.document_ids[kb]:
        raise ApiError(404, "NOT_FOUND", "资源不可用。")
    return row


@router.get("/tasks/{task_id}", responses=error_responses(404))
def get_task(task_id: Identifier, request: Request, identity: Current) -> IngestTask:
    with request.app.state.account_lock:
        return IngestTask.model_validate(visible_task(request, identity, task_id))


@router.post("/tasks/{task_id}/cancel", responses=error_responses(404, 409))
def cancel_task(task_id: Identifier, request: Request, identity: Current) -> IngestTask:
    with request.app.state.account_lock:
        row = visible_task(request, identity, task_id)
        if row["status"] == "CANCELLED":
            return IngestTask.model_validate(row)
        updated = request.app.state.ingest_tasks.finish(task_id, "CANCELLED")
        request.app.state.ingest_wakeup.set()
        if not updated:
            raise ApiError(409, "INVALID_STATE", "任务已结束。")
        return IngestTask.model_validate(updated)


class Correction(BaseModel):
    company: str = Field("",max_length=128)
    year: int | None = Field(None,ge=1900,le=2100)
    document_type: str = Field("",max_length=128)
    ticker: str = Field("",max_length=32)
    aliases: list[Identifier] = Field(default_factory=list,max_length=16)


@router.post("/documents/{document_id}/reindex",status_code=202,responses=error_responses(404,409,422))
def reindex(document_id: Identifier, kb_id: Identifier, data: Correction, request: Request,
            identity: Current) -> IngestTask:
    app=request.app.state
    request.state.audit_objects=[kb_id]
    with app.account_lock:
        user,scope=manage_library(request,identity,kb_id)
        row=app.permissions.publications.find_one({"knowledge_base_id":kb_id,"document_id":document_id,
                                                   "status":"READY"})
        if not row or document_id not in scope.document_ids[kb_id]:
            raise ApiError(404,"NOT_FOUND","资源不可用。")
        try:
            task=enqueue_rebuild(app,row,user.id,data.model_dump(exclude_unset=True))
        except ValueError:
            raise ApiError(409,"INVALID_STATE","请检查队列、原件或图谱状态。") from None
    app.ingest_wakeup.set()
    return task
