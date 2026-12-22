"""生成真实 TXT 编码或离线样例向量。"""

import argparse
from dataclasses import replace
from pathlib import Path

from app.adapters.bge_m3 import BgeEncoder
from app.adapters.ingest_model import IngestModel
from app.config import PROJECT_ROOT, load_config

from ..document_metadata import subject_texts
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
            if self.model is None or not state.search_texts:
                raise ValueError("真实向量编码需要本机模型配置及检索文本")
            bge = BgeEncoder.configured(self.model.config)
            subjects = subject_texts(state)
            vectors = bge.encode([item.text for item in state.search_texts], check=state.require_ingest_access)
            names = bge.encode(list(subjects.values()), check=state.require_ingest_access)
            subject_vectors = tuple(
                Embedding(key, dense, sparse) for key, (dense, sparse) in zip(subjects, names, strict=True)
            )
            embeddings = tuple(
                Embedding(item.chunk_id, dense, sparse)
                for item, (dense, sparse) in zip(state.search_texts, vectors, strict=True)
            )
            return replace(
                state, embeddings=embeddings, subject_embeddings=subject_vectors, embedding_model_id=bge.model_id
            )
        embeddings = tuple(
            Embedding(item.chunk_id, (float(len(item.text)), float(len(item.text.splitlines()))))
            for item in state.search_texts
        )
        return replace(state, embeddings=embeddings)


if __name__ == "__main__":
    state = replace(demo_state(), search_texts=(SearchText("demo-doc-1", "样例文本"),))
    parser = argparse.ArgumentParser(description="验证向量编码")
    parser.add_argument("--env-file", type=Path)
    args = parser.parse_args()
    if args.env_file:
        config = load_config(PROJECT_ROOT / "configs/demo.yaml", args.env_file)
        state = replace(state, document_path=Path(state.filename))
        result = NodeGenerateEmbeddings(IngestModel(config))(state)
        print("本地编码维度", len(result.embeddings[0].values))
    else:
        print("模拟向量", NodeGenerateEmbeddings()(state).embeddings)
