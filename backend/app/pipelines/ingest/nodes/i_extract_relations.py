"""可选抽取真实文本关系并绑定原文证据。"""

import json
from dataclasses import replace

from app.adapters.ingest_model import IngestModel
from app.config import PROJECT_ROOT
from app.repositories.txt_relations import TxtRelations

from ..base import NodeBase
from ..state import Chunk, IngestState, Relation, demo_state


class NodeExtractRelations(NodeBase):
    """可选抽取真实文本关系并绑定原文证据。"""

    name = "i_extract_relations"

    def __init__(self, model: IngestModel | None = None, repository: TxtRelations | None = None):
        self.model = model
        self.repository = repository

    def process(self, state: IngestState) -> IngestState:
        """识别虚构年报中的固定句子，将关系与来源切片绑定。"""
        if state.document_path is not None:
            if self.repository is None:
                return replace(state, relations=())
            select = state.choose_graph_chunks
            chunks = select(state.chunks) if select else tuple(chunk for chunk in state.chunks if chunk.text)
            if not chunks:
                return replace(state, warnings=(*state.warnings, "GRAPH_SCOPE_EMPTY"))
            relations = self._extract(chunks, state.require_graph_access)
            if state.require_graph_access:
                state.require_graph_access()
            self.repository.stage(state, relations)
            return replace(state, relations=relations, graph_ready=True)
        relations = tuple(
            Relation("青禾银行", "发行", "绿色债券", chunk.chunk_id)
            for chunk in state.chunks
            if "青禾银行发行绿色债券。" in chunk.text
        )
        return replace(state, relations=relations)


    def _extract(self, chunks: tuple[Chunk, ...], require_access=None) -> tuple[Relation, ...]:
        """逐片抽取，整份文档全部验证后才写入图谱。"""
        if self.model is None:
            raise ValueError("启用关系抽取需要模型配置")
        prompt = (PROJECT_ROOT / "prompts/ingest/extract_relations.txt").read_text(encoding="utf-8")
        relations = []
        for chunk in chunks:
            if require_access:
                require_access()
            payload = self.model.request("chat/completions", "LLM_DEFAULT_MODEL", {
                "messages": [{"role": "system", "content": prompt},
                             {"role": "user", "content": chunk.text}],
                "response_format": {"type": "json_object"},
            })
            message = payload["choices"][0]["message"]["content"]
            rows = json.loads(message)["relations"]
            if not isinstance(rows, list) or len(rows) > 5:
                raise ValueError("关系抽取结果格式无效")
            relations.extend(self._relation(row, chunk) for row in rows)
        return tuple(dict.fromkeys(relations))

    @staticmethod
    def _relation(row: dict, chunk: Chunk) -> Relation:
        """拒绝缺少来源或与原文不一致的关系。"""
        subject, predicate, object_name, quote = (row[name] for name in (
            "subject", "predicate", "object", "quote"
        ))
        if any(not isinstance(value, str) or not value.strip()
               for value in (subject, predicate, object_name, quote)):
            raise ValueError("关系抽取缺少必要字段")
        if quote.replace("\r\n", "\n") not in chunk.text.replace("\r\n", "\n"):
            raise ValueError("关系摘录无法在切片回查")
        if subject not in quote or object_name not in quote:
            raise ValueError("关系实体无法在摘录回查")
        year = row.get("year")
        if year is not None and (type(year) is not int or not 1900 <= year <= 2200 or str(year) not in quote):
            raise ValueError("关系年份无法在摘录回查")
        return Relation(subject, predicate, object_name, chunk.chunk_id, quote, year, chunk.page, chunk.section)


if __name__ == "__main__":
    state = replace(
        demo_state(), chunks=(Chunk("demo-doc-1", 1, "青禾银行发行绿色债券。"),)
    )
    print("模拟关系", NodeExtractRelations()(state).relations)
