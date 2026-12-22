"""用已有 MCP SDK 环境执行一次百炼搜索，只返回有效的公开网页。"""

import asyncio
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit


async def search(payload):
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client

    headers = {"Authorization": "Bearer " + payload["token"]}
    async with streamablehttp_client(payload["url"], headers=headers) as (reader, writer, _):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            result = await session.call_tool("bailian_web_search", {"query": payload["query"], "count": 5})
            if result.isError:
                raise RuntimeError("搜索失败")
            return [part.text for part in result.content if part.type == "text"]


def pages(value):
    if isinstance(value, str):
        if value.strip().startswith(("{", "[")):
            yield from pages(json.loads(value))
    elif isinstance(value, list):
        for item in value:
            yield from pages(item)
    elif isinstance(value, dict):
        if "title" in value and "url" in value:
            yield value
        else:
            for item in value.values():
                yield from pages(item)


def web_hits(config, question, *, check=None):
    from pydantic import HttpUrl, ValidationError
    from app.adapters.model_process import run_model_process
    from app.repositories.query_sources import Hit

    env = config.environment
    url = env["MCP_DASHSCOPE_BASE_URL"]
    if urlsplit(url).scheme != "https":
        raise ValueError("需要 HTTPS 搜索服务")
    payload = {"url": url, "token": env["OPENAI_API_KEY_ALI"], "query": question}
    command = [env.get("MCP_PYTHON") or env.get("BGE_PYTHON") or sys.executable, str(Path(__file__).resolve())]
    output = run_model_process(command, json.dumps(payload), 45, check)
    hits = {}
    for page in pages(json.loads(output)):
        try:
            address = HttpUrl(page["url"])
        except ValidationError:
            continue
        title = str(page.get("title") or "").strip()
        snippet = str(page.get("snippet") or page.get("summary") or page.get("content") or "").strip()
        if not title or not snippet or address.username or address.password:
            continue
        key = str(address).split("#")[0]
        published_at = page.get("publish_time") or page.get("date")
        hits.setdefault(key, Hit(key, snippet[:2000], 1 / (1 + len(hits)), url=key,
                                 title=title, published_at=published_at if isinstance(published_at, str) else None))
    return list(hits.values())[:5]


if __name__ == "__main__":
    json.dump(asyncio.run(search(json.load(sys.stdin))), sys.stdout)
