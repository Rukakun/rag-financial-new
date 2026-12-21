"""调用视觉模型生成独立于图注的说明。"""

from base64 import b64encode
from dataclasses import dataclass
from json import loads

from app.config import PROJECT_ROOT

from .ingest_model import IngestModel


@dataclass(frozen=True)
class FigureCaption:
    kind: str  # 图表类型
    title: str  # 识别的图表标题
    description: str  # 视觉说明


def describe_figure(model: IngestModel, image: bytes) -> FigureCaption:
    prompt = (PROJECT_ROOT / "prompts/ingest/describe_figure.txt").read_text(encoding="utf-8")
    data_url = "data:image/png;base64," + b64encode(image).decode("ascii")
    result = model.request("chat/completions", "VL_MODEL", {
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": data_url}},
        ]}],
        "temperature": 0.1, "max_tokens": 500,
    })
    text = result["choices"][0]["message"]["content"]
    if not isinstance(text, str) or not text.strip():
        raise ValueError("视觉模型未返回图表描述")
    text = text.strip()
    if text.startswith("```json") and text.endswith("```"):
        text = text[7:-3].strip()
    item = loads(text)
    kind, title, description = (item[key] for key in ("type", "title", "description"))
    if not all(isinstance(value, str) for value in (kind, title, description)) or not description.strip():
        raise ValueError("视觉说明结构无效")
    return FigureCaption(kind.strip()[:80], title.strip()[:300], description.strip()[:2400])
