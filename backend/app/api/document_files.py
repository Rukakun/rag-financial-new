"""授权后按服务端记录读取上传原件、PDF 页面或原图。"""

from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Path, Request, Response

from app.adapters.pdf_parser import render_pdf_page
from app.pipelines.ingest.upload_files import figure_path, original_path
from .auth import Current
from .contracts import ApiError, Identifier, error_responses, string_header
from .txt_documents import _available_document, require_same_access

router = APIRouter()
FILE_BYTES = {"schema": {"type": "string", "format": "binary"}}
PRIVATE_FILE = {"Cache-Control": "no-store"}


@router.get("/documents/{document_id}/file", response_class=Response, responses={
    **error_responses(403, 404, 409),
    200: {"content": {"application/pdf": FILE_BYTES, "text/plain": FILE_BYTES},
          "headers": {"Content-Disposition": string_header("内联预览及原始文件名。")}},
})
def read_original(document_id: Identifier, request: Request, identity: Current, kb_id: Identifier | None = None):
    app = request.app.state
    with app.account_lock:
        row, scope = _available_document(request, identity, document_id, kb_id)
        try:
            path = original_path(app.upload_root, row["task_id"], row["filename"])
            content = path.read_bytes()
        except (ValueError, FileNotFoundError):
            raise ApiError(404, "NOT_FOUND", "资源不可用。") from None
        require_same_access(request, identity, scope)
    headers = {**PRIVATE_FILE, "Content-Disposition": "inline; filename*=UTF-8''" + quote(row["filename"], safe="")}
    mime = "application/pdf" if path.suffix == ".pdf" else "text/plain"
    return Response(content=content, media_type=mime, headers=headers)


@router.get("/documents/{document_id}/file/pages/{page}", response_class=Response, responses={
    **error_responses(403, 404, 409, 422),
    200: {"content": {"image/png": FILE_BYTES},
          "headers": {"X-PDF-Pages": {"schema": {"type": "integer"}, "description": "PDF 总页数。"}}},
})
def read_pdf_page(document_id: Identifier, page: Annotated[int, Path(ge=1)], request: Request,
                  identity: Current, kb_id: Identifier | None = None):
    app = request.app.state
    with app.account_lock:
        row, scope = _available_document(request, identity, document_id, kb_id)
        try:
            path = original_path(app.upload_root, row["task_id"], row["filename"])
        except ValueError:
            raise ApiError(404, "NOT_FOUND", "资源不可用。") from None
    if path.suffix != ".pdf":
        raise ApiError(422, "INVALID_INPUT", "此原件不是 PDF。")
    try:
        image, pages = render_pdf_page(path, page)
    except IndexError:
        raise ApiError(422, "INVALID_INPUT", "PDF 页码超出范围。") from None
    except ValueError:
        if not path.is_file():
            raise ApiError(404, "NOT_FOUND", "资源不可用。") from None
        raise ApiError(409, "INVALID_STATE", "PDF 原件暂不可预览。") from None
    require_same_access(request, identity, scope)
    return Response(content=image, media_type="image/png", headers={**PRIVATE_FILE, "X-PDF-Pages": str(pages)})


@router.get("/documents/{document_id}/assets/{asset_id}", response_class=Response, responses={
    **error_responses(403, 404, 409),
    200: {"content": {"image/png": FILE_BYTES}},
})
def read_asset(document_id: Identifier, asset_id: Identifier, request: Request, identity: Current,
               kb_id: Identifier | None = None):
    app = request.app.state
    with app.account_lock:
        row, scope = _available_document(request, identity, document_id, kb_id)
        key = {name: row[name] for name in ("task_id", "knowledge_base_id", "document_id")}
        if not app.db.rag_demo_txt_chunks.find_one({**key, "asset_id": asset_id}, {"_id": 1}):
            raise ApiError(404, "NOT_FOUND", "资源不可用。")
        try:
            content = figure_path(app.upload_root, row["task_id"], asset_id).read_bytes()
        except (ValueError, FileNotFoundError):
            raise ApiError(404, "NOT_FOUND", "资源不可用。") from None
        require_same_access(request, identity, scope)
    return Response(content=content, media_type="image/png", headers=PRIVATE_FILE)
