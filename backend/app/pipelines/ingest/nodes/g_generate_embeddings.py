"""生成真实 TXT 编码或离线样例向量。"""

import argparse
from dataclasses import replace
from pathlib import Path

from app.adapters.bge_m3 import BgeEncoder
from app.adapters.ingest_model import IngestModel
from app.config import PROJECT_ROOT, load_config

from ..base import NodeBase
from ..state import Embedding, IngestState, SearchText, demo_state


class NodeGenerateEmbeddings(NodeBase):
    """生成真实 TXT 编码或离线样例向量。"""

    name = "g_generate_embeddings"

    def __init__(self, model: IngestModel | None = None):
        self.model = model

    def process(self, state: IngestState) -> IngestState:
        """取检索文本的字符数和行数作为两个模拟维度。"""
        if state.document_path is not None:
            bge = BgeEncoder.configured(self.model.config) if isinstance(self.model, IngestModel) else None
            if bge is not None:
                if state.require_ingest_access:
                    state.require_ingest_access()
                vectors = bge.encode([item.text for item in state.search_texts])
                embeddings = tuple(Embedding(item.chunk_id, dense, sparse)
                                   for item, (dense, sparse) in zip(state.search_texts, vectors, strict=True))
                return replace(state, embeddings=embeddings, embedding_model_id=bge.model_id)
            return replace(state, embeddings=self._encode(state.search_texts, state.require_ingest_access))
        embeddings = tuple(
            Embedding(item.chunk_id, (float(len(item.text)), float(len(item.text.splitlines()))))
            for item in state.search_texts
        )
        return replace(state, embeddings=embeddings)


    def _encode(self, texts: tuple[SearchText, ...], require_access=None) -> tuple[Embedding, ...]:
        """分批提交检索文本，确保整份文档使用同一维度。"""
        if self.model is None or not texts:
            raise ValueError("真实向量编码需要模型配置及检索文本")
        embeddings = []
        for start in range(0, len(texts), 8):
            batch = texts[start:start + 8]
            if require_access:
                require_access()
            vectors = self.model.embed([item.text for item in batch])
            embeddings.extend(Embedding(item.chunk_id, v) for item, v in zip(batch, vectors, strict=True))
        if len({len(item.values) for item in embeddings}) != 1:
            raise ValueError("编码批次维度不一致")
        return tuple(embeddings)


if __name__ == "__main__":
    state = replace(demo_state(), search_texts=(SearchText("demo-doc-1", "样例文本"),))
    parser = argparse.ArgumentParser(description="验证向量编码")
    parser.add_argument("--env-file", type=Path)
    args = parser.parse_args()
    if args.env_file:
        config = load_config(PROJECT_ROOT / "configs/demo.yaml", args.env_file)
        state = replace(state, document_path=Path(state.filename))
        result = NodeGenerateEmbeddings(IngestModel(config))(state)
        print("API 编码维度", len(result.embeddings[0].values))
    else:
        print("模拟向量", NodeGenerateEmbeddings()(state).embeddings)
