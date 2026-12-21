"""调用视觉模型生成独立于图注的说明。"""

from base64 import b64encode

from app.config import PROJECT_ROOT

from .ingest_model import IngestModel


def describe_figure(model: IngestModel, image: bytes) -> str:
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
    return text.strip()[:2400]
