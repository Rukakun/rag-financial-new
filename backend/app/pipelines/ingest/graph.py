"""按 A 到 J 的顺序编排入库节点。"""

import logging

from app.adapters.ingest_model import IngestModel
from app.repositories.txt_publication import TxtPublication
from app.repositories.txt_relations import TxtRelations

from .nodes.a_validate_document import NodeValidateDocument
from .nodes.b_parse_document import NodeParseDocument
from .nodes.c_clean_content import NodeCleanContent
from .nodes.d_describe_figures import NodeDescribeFigures
from .nodes.e_split_chunks import NodeSplitChunks
from .nodes.f_enrich_metadata import NodeEnrichMetadata
from .nodes.g_generate_embeddings import NodeGenerateEmbeddings
from .nodes.h_store_indexes import NodeStoreIndexes
from .nodes.i_extract_relations import NodeExtractRelations
from .nodes.j_verify_and_publish import NodeVerifyAndPublish
from .state import IngestState, demo_state


def run_ingest(
    state: IngestState, *, model: IngestModel | None = None,
    publication: TxtPublication | None = None, relations: TxtRelations | None = None, execute=None,
) -> IngestState:
    """依次执行十个节点并返回最终状态。"""
    if state.document_path is not None and (publication is None or model is None):
        raise ValueError("真实 TXT 入库需要模型和发布配置")
    nodes = (
        NodeValidateDocument(),
        NodeParseDocument(),
        NodeCleanContent(),
        NodeDescribeFigures(),
        NodeSplitChunks(),
        NodeEnrichMetadata(),
        NodeGenerateEmbeddings(model),
        NodeStoreIndexes(publication.index if publication else None),
        NodeExtractRelations(model, relations),
        NodeVerifyAndPublish(publication, relations),
    )
    for position, node in enumerate(nodes):
        state = execute(position, node, state) if execute else node(state)
    return state


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    result = run_ingest(demo_state())
    print("模拟发布摘要", result.simulated_result)
