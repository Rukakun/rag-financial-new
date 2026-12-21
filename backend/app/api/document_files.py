"""授权后按服务端记录读取上传原件或原图。"""

from urllib.parse import quote

from fastapi import APIRouter, Request, Response

from app.pipelines.ingest.upload_files import figure_path, original_path
from .auth import Current
from .contracts import ApiError, Identifier
from .txt_documents import _available_document, require_same_access

router = APIRouter()


@router.get("/documents/{document_id}/file")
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
    headers = {"Content-Disposition": "inline; filename*=UTF-8''" + quote(row["filename"], safe="")}
    mime = "application/pdf" if path.suffix == ".pdf" else "text/plain"
    return Response(content=content, media_type=mime, headers=headers)


@router.get("/documents/{document_id}/assets/{asset_id}")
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
    return Response(content=content, media_type="image/png")
