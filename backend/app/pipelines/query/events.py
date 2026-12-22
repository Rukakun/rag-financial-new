"""SSE 事件帧的数据结构与编码。"""

import json
from dataclasses import dataclass

from app.repositories.query_sources import Hit


def citation_locator(item) -> dict:
    """按 SP-09 的 locator 字段还原本地来源定位。"""
    return {"knowledge_base_id": item.knowledge_base_id, "document_id": item.document_id,
            "chunk_id": item.chunk_id, "filename": item.filename, "page": item.page,
            "section": item.section, "paragraph": item.paragraph,
            "start_line": item.start_line, "end_line": item.end_line,
            "asset_id": item.asset_id}


@dataclass
class EventStream:
    """按 seq 递增编码事件帧，trace_id 与 turn_id 全流不变。"""

    trace_id: str  # 本次请求追踪标识
    turn_id: str  # 本轮标识
    seq: int = 0  # 已发出的帧数

    def frame(self, event: str, data: dict) -> str:
        """编码一帧，data 为完整业务载荷。"""
        self.seq += 1
        payload = {"trace_id": self.trace_id, "turn_id": self.turn_id, "seq": self.seq,
                   "event": event, "data": data}
        return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"

    def status(self, stage: str, message: str) -> str:
        """进度帧，区分开始处理与首个正文。"""
        return self.frame("status", {"stage": stage, "message": message})

    def citation(self, number: int, item) -> str:
        """引用帧使用本地定位或检索器提供的网页元数据。"""
        if isinstance(item, Hit):
            return self.frame("citation", {"n": number, "kind": "web", "title": item.title,
                                           "locator": None, "url": item.url,
                                           "published_at": item.published_at, "available": True})
        locator = citation_locator(item)
        return self.frame("citation", {"n": number, "kind": "figure" if item.asset_id else "text", "title": item.filename,
                                       "locator": locator, "url": None, "published_at": None,
                                       "available": True})

    def content(self, delta: str) -> str:
        """正文增量帧，按 seq 追加。"""
        return self.frame("content", {"delta": delta})

    def usage(self, meter, elapsed_ms: float, ttft_ms: float | None) -> str:
        """用量帧，未知 Token 数为 null。"""
        return self.frame("usage", {"input_tokens": meter.input_tokens,
                                    "output_tokens": meter.output_tokens,
                                    "elapsed_ms": elapsed_ms, "ttft_ms": ttft_ms})

    def error(self, code: str, message: str) -> str:
        """流内不可恢复错误帧，随后发送失败终态。"""
        return self.frame("error", {"code": code, "message": message})

    def done(self, status: str) -> str:
        """终态帧，连接可写时恰好一次。"""
        return self.frame("done", {"status": status})
