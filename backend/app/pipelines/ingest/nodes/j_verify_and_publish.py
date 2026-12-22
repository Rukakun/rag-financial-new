"""核验索引和关系来源并发布。"""

from collections import Counter
from dataclasses import replace

from app.repositories.financial_index import collections
from app.repositories.txt_publication import TxtPublication
from app.repositories.txt_relations import TxtRelations

from ..base import NodeBase
from ..state import IngestState, PublishedResult, Relation, SimulatedResult, demo_state


class GraphVerificationFailed(ValueError):
    """图谱回读失败，主索引可独立发布。"""


class NodeVerifyAndPublish(NodeBase):
    """核验索引和关系来源并发布。"""

    name = "j_verify_and_publish"

    def __init__(self, publication: TxtPublication | None = None, relations: TxtRelations | None = None):
        self.publication = publication
        self.relations = relations

    def process(self, state: IngestState) -> IngestState:
        """确认至少登记一个切片，且每条关系的来源都已登记。"""
        indexed_ids = set(state.indexed_chunk_ids)
        if not indexed_ids:
            raise ValueError("至少需要一个已登记的切片")
        if any(relation.chunk_id not in indexed_ids for relation in state.relations):
            raise ValueError("关系来源未登记到索引")
        if state.document_path is not None:
            return self._publish_txt(state)
        result = SimulatedResult(len(indexed_ids), len(state.relations))
        return replace(state, simulated_result=result)


    def _publish_txt(self, state: IngestState) -> IngestState:
        """回查真实切片、向量和关系，最后写入 READY 记录。"""
        if self.publication is None:
            raise ValueError("需要配置真实入库发布")
        if state.indexed_chunk_ids != tuple(chunk.chunk_id for chunk in state.chunks):
            raise ValueError("索引范围与切片标识不一致")
        originals = {block.paragraph: block.text for block in state.blocks}
        captions = {figure.asset_id: figure.caption for figure in state.figure_descriptions}
        for chunk in state.chunks:
            if chunk.spans:
                parts = [originals[p][start:start+size] for p,start,size in chunk.spans]
                if "\n".join(parts) != chunk.text:
                    raise ValueError("拼合切片无法回查")
                continue
            offset = chunk.paragraph_offset
            raw = captions[chunk.asset_id] if chunk.asset_id else originals[chunk.paragraph]
            if offset is None or offset < 0 or raw[offset:offset + len(chunk.text)] != chunk.text:
                raise ValueError("切片无法按原始位置回查")
        if not state.indexes_verified:
            self.publication.verify_indexes(state)
        try:
            persisted = self.relations.read(state) if self.relations is not None and state.graph_ready else ()
        except Exception as error:
            raise GraphVerificationFailed("Neo4j 无法回读") from error
        if Counter(persisted) != Counter(state.relations):
            raise GraphVerificationFailed("Neo4j 关系回读不一致")
        result = PublishedResult(
            len(state.indexed_chunk_ids), len(state.relations),
            collections(state.embedding_model_id)[0] if state.subject_embeddings else
            self.publication.index.collection_name(state.task_id),
        )
        self.publication.publish(state, result)
        return replace(state, published_result=result)


if __name__ == "__main__":
    state = replace(
        demo_state(),
        indexed_chunk_ids=("demo-doc-1",),
        relations=(Relation("青禾银行", "发行", "绿色债券", "demo-doc-1"),),
    )
    print("模拟发布摘要", NodeVerifyAndPublish()(state).simulated_result)
