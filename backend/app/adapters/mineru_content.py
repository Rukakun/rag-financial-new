"""从 MinerU 结果提取可用定位、图注和图片引用。"""

from collections.abc import Callable
from dataclasses import dataclass

from app.pipelines.ingest.state import FigureSource

from .figure_images import DEFAULT_FIGURES, as_png


@dataclass(frozen=True)
class MineruResult:
    rows: list[dict]  # 解析器返回的正文清单
    figures: tuple[FigureSource, ...]  # 通过格式及体积检查的原图
    warnings: tuple[str, ...] = ()  # 缺失的图片资源不阻断正文


def caption(row: dict) -> str:
    value = row.get("img_caption") or row.get("image_caption") or row.get("table_caption") or row.get("text") or ""
    if isinstance(value, list):
        return "\n".join(part for part in value if isinstance(part, str)).strip()
    return value.strip() if isinstance(value, str) else ""


def image_rows(rows: list[dict], read: Callable[[str], bytes], limit: int = DEFAULT_FIGURES) -> MineruResult:
    pictures = []
    warnings = set()
    for row in rows:
        key = row.get("image_ref") or row.get("img_path")
        if not key or row.get("type") not in {"image", "table", "chart", "figure"}:
            continue
        page = row.get("page")
        if page is None and isinstance(row.get("page_idx"), int):
            page = row["page_idx"] + 1
        try:
            image = as_png(read(key))
        except Exception:
            warnings.add("FIGURE_SOURCE_UNAVAILABLE")
            continue
        pictures.append(FigureSource(page, caption(row), image))
        if len(pictures) >= limit:
            break
    return MineruResult(rows, tuple(pictures), tuple(sorted(warnings)))
