"""按 a 到 j 的顺序编排离线入库节点。"""

import logging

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


def run_ingest(state: IngestState) -> IngestState:
    """依次执行十个节点并返回最终状态。"""
    if state.document_path is not None:
        raise ValueError("真实 TXT 当前仅支持运行 A 节点")
    nodes = (
        NodeValidateDocument(),
        NodeParseDocument(),
        NodeCleanContent(),
        NodeDescribeFigures(),
        NodeSplitChunks(),
        NodeEnrichMetadata(),
        NodeGenerateEmbeddings(),
        NodeStoreIndexes(),
        NodeExtractRelations(),
        NodeVerifyAndPublish(),
    )
    for node in nodes:
        state = node(state)
    return state


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    result = run_ingest(demo_state())
    print("模拟发布摘要", result.simulated_result)
