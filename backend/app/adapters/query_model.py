"""查询理解及假设文本的模型调用。"""

import asyncio
import json
from dataclasses import dataclass
from typing import Any

from app.config import PROJECT_ROOT

ANSWER_LIMIT = 600


@dataclass
class Meter:
    """累计本轮模型调用的 Token 用量，未知项保持 None。"""

    input_tokens: int | None = None  # 输入 Token 合计
    output_tokens: int | None = None  # 输出 Token 合计

    def add(self, usage: Any) -> None:
        """累加一次调用的用量，字段缺失或非法时保持已知值。"""
        if not isinstance(usage, dict):
            return
        for key, name in (("prompt_tokens", "input_tokens"), ("completion_tokens", "output_tokens")):
            value = usage.get(key)
            if type(value) is int and value >= 0:
                setattr(self, name, value + (getattr(self, name) or 0))


class MeteredModel:
    """转发模型调用并累计用量，不改变调用方拿到的响应。"""

    def __init__(self, model, meter: Meter, check=None):
        self.model = model
        self.meter = meter
        self.check = check

    def embed(self, texts):
        if self.check and hasattr(self.model, "request_checked"):
            response = self.request("embeddings", "EMBEDDING_MODEL", {"input": texts})
            return self.model.decode_embeddings(texts, response)
        return self.model.embed(texts)

    def request(self, endpoint, model_variable, payload):
        checked = getattr(self.model, "request_checked", None)
        if checked and self.check:
            response = asyncio.run(checked(endpoint, model_variable, payload, self.check))
        else:
            response = self.model.request(endpoint, model_variable, payload)
        if isinstance(response, dict):
            self.meter.add(response.get("usage"))
        return response


def complete(model, question: str, prompt_name: str, history: tuple = ()) -> str:
    """按提示词调用模型，理解节点可附带最近几轮问答用于消解指代。"""
    prompt = (PROJECT_ROOT / "prompts/query" / f"{prompt_name}.txt").read_text(encoding="utf8")
    settings = ({"temperature": 0, "response_format": {"type": "json_object"}}
                if prompt_name == "understand" else {"temperature": 0.3, "max_tokens": 300})
    content = question if not history else json.dumps({
        "question": question,
        "history": [{"question": turn.question, "answer": turn.answer[:ANSWER_LIMIT]} for turn in history],
    }, ensure_ascii=False)
    response = model.request("chat/completions", "LLM_DEFAULT_MODEL", {
        "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": content}],
        **settings,
    })
    content = response["choices"][0]["message"]["content"]
    if not isinstance(content, str) or not content.strip():
        raise ValueError("模型输出为空")
    return content.strip()
