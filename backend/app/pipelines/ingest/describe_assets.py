"""为当前任务保存 PDF 原图与独立视觉描述。"""

from collections.abc import Callable
from uuid import uuid4

from app.adapters.figure_model import FigureCaption, describe_figure
from app.adapters.pdf_figures import source_figures

from .state import FigureDescription, IngestState
from .upload_files import figure_path


def capture_pdf_figures(app, state: IngestState, model, require_access: Callable):
    descriptions = []
    warnings = set()
    sources = state.parsed_figures or source_figures(state.document_path, state.max_figures)
    for ordinal, source in enumerate(sources, 1):
        require_access()
        asset_id = uuid4().hex
        target = figure_path(app.upload_root, state.task_id, asset_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.image)
        try:
            description = describe_figure(model, source.image)
        except Exception:
            description = FigureCaption("", "", "")
            warnings.add("FIGURE_DESCRIPTION_FAILED")
        if description.description or source.caption:
            descriptions.append(FigureDescription(
                max(block.paragraph for block in state.blocks) + ordinal, description.description,
                asset_id, source.page, source.caption, description.kind, description.title,
            ))
        else:
            target.unlink(missing_ok=True)
    return tuple(descriptions), tuple(sorted(warnings))
