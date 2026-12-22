"""调用入库使用的 OpenAI 兼容模型接口。"""

import asyncio
from math import isfinite

import httpx

from app.config import DemoConfig


class IngestModel:
    """校验模型配置和编码结果，异常仅带接口状态。"""

    def __init__(self, config: DemoConfig):
        self.config = config

    def request(self, endpoint: str, model_variable: str, payload: dict) -> dict:
        """发送单次请求，不记录正文、地址或凭据。"""
        url, fields = self._request_args(endpoint, model_variable, payload)
        try:
            response = httpx.post(url, **fields)
        except httpx.HTTPError as error:
            raise RuntimeError(f"{model_variable} 连接失败（{type(error).__name__}）") from None
        return self._response(response, model_variable)

    def _request_args(self, endpoint, model_variable, payload):
        env = self.config.environment
        base, key, model = (env.get(name) for name in (
            "OPENAI_API_BASE", "OPENAI_API_KEY_ALI", model_variable
        ))
        if not all((base, key, model)):
            raise ValueError(f"模型配置缺失（{model_variable}）")
        try:
            url = httpx.URL(base)
            if url.scheme != "https" or not url.host or url.userinfo or url.query or url.fragment:
                raise ValueError("模型接口需要有效的 HTTPS 地址")
        except httpx.InvalidURL:
            raise ValueError("模型接口需要有效的 HTTPS 地址") from None
        return f"{str(url).rstrip('/')}/{endpoint}", {
            "json": {"model": model, **payload}, "headers": {"Authorization": f"Bearer {key}"},
            "follow_redirects": False, "timeout": self.config.ingest_model_timeout_seconds,
        }

    @staticmethod
    def _response(response, model_variable):
        if not response.is_success:
            raise RuntimeError(f"{model_variable} HTTP {response.status_code}")
        return response.json()

    async def request_checked(self, endpoint, model_variable, payload, check):
        """断连或失权时取消正在等待的模型 HTTP 请求。"""
        check()
        url, fields = self._request_args(endpoint, model_variable, payload)
        try:
            async with httpx.AsyncClient() as client:
                pending = asyncio.create_task(client.post(url, **fields))
                try:
                    while not (await asyncio.wait({pending}, timeout=0.2))[0]:
                        check()
                    check()
                    response = pending.result()
                finally:
                    if not pending.done():
                        pending.cancel()
                    await asyncio.gather(pending, return_exceptions=True)
        except httpx.HTTPError as error:
            raise RuntimeError(f"{model_variable} 连接失败（{type(error).__name__}）") from None
        return self._response(response, model_variable)

    def embed(self, texts: list[str]) -> tuple[tuple[float, ...], ...]:
        """按响应 index 还原向量顺序，并拒绝空值、非有限数和混合维度。"""
        return self.decode_embeddings(texts, self.request("embeddings", "EMBEDDING_MODEL", {"input": texts}))

    @staticmethod
    def decode_embeddings(texts, response):
        """复用普通与可取消编码请求的响应校验。"""
        rows = response["data"]
        by_index = {row["index"]: row["embedding"] for row in rows}
        if len(rows) != len(texts) or set(by_index) != set(range(len(texts))):
            raise ValueError("编码结果与请求条目不匹配")
        vectors = tuple(tuple(by_index[index]) for index in range(len(texts)))
        if len({len(vector) for vector in vectors}) != 1 or not vectors[0]:
            raise ValueError("编码结果维度不一致或为空")
        if any(type(value) not in (int, float) or not isfinite(value)
               for vector in vectors for value in vector):
            raise ValueError("编码结果包含非法数值")
        return vectors
