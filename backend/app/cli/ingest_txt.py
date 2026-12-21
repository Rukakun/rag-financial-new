"""本机命令行执行真实 TXT 入库及远程回读。"""

import argparse
import logging
from dataclasses import replace
from pathlib import Path

from app.adapters.ingest_model import IngestModel
from app.config import PROJECT_ROOT, load_config
from app.logging_setup import setup_cli_logging
from app.pipelines.ingest.base import NodeExecutionError
from app.pipelines.ingest.graph import run_ingest
from app.pipelines.ingest.state import IngestState, demo_state
from app.repositories.txt_index import TxtIndex
from app.repositories.txt_publication import PublicationUncertain, TxtPublication
from app.repositories.txt_relations import TxtRelations

LOGGER = logging.getLogger("app.cli.ingest_txt")
STAGING_NODES = {"h_store_indexes", "i_extract_relations", "j_verify_and_publish"}


def _cleanup(
    state: IngestState, index: TxtIndex, relations: TxtRelations | None, *, clean_graph: bool,
) -> bool:
    """独立清理当前任务的暂存资源，日志只记录异常类别。"""
    actions = [index.drop_staging]
    if relations is not None and clean_graph:
        actions.append(relations.drop_staging)
    removed = True
    for action in actions:
        try:
            action(state)
        except Exception as error:
            removed = False
            LOGGER.error("stage=cleanup resource=%s error=%s", action.__qualname__, type(error).__name__)
    return removed


def _run(
    state: IngestState, model: IngestModel, publication: TxtPublication,
    relations: TxtRelations | None, *, verify_only: bool,
) -> int:
    """运行入库，在明确失败或验收完成后清理当前任务。"""
    try:
        result = run_ingest(state, model=model, publication=publication, relations=relations)
    except NodeExecutionError as error:
        cause = error.__cause__
        message = str(cause)
        detail = message if (
            isinstance(cause, PublicationUncertain)
            or message.startswith(("EMBEDDING_MODEL ", "LLM_DEFAULT_MODEL ", "模型配置缺失"))
        ) else ""
        LOGGER.error("stage=ingest node=%s error=%s detail=%s",
                     error.node_name, type(cause).__name__, detail)
        if error.node_name in STAGING_NODES and not isinstance(cause, PublicationUncertain):
            _cleanup(state, publication.index, relations, clean_graph=error.node_name != "h_store_indexes")
        return 1
    summary = result.published_result
    LOGGER.info("stage=publish status=READY chunks=%d dimensions=%d relations=%d",
                summary.indexed_chunk_count, len(result.embeddings[0].values), summary.relation_count)
    if verify_only:
        try:
            publication.withdraw(state)
        except Exception as error:
            LOGGER.error("stage=withdraw error=%s", type(error).__name__)
            return 1
        removed = _cleanup(state, publication.index, relations, clean_graph=True)
        LOGGER.info("stage=cleanup status=%s", "removed" if removed else "failed")
        return int(not removed)
    return 0


def main() -> int:
    """读取显式参数并为每次导入生成独立任务。"""
    logging.basicConfig(handlers=[logging.NullHandler()], force=True)
    parser = argparse.ArgumentParser(description="导入本地 UTF-8 TXT")
    parser.add_argument("--file", type=Path, required=True)
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--config", type=Path, default=PROJECT_ROOT / "configs/demo.yaml")
    parser.add_argument("--kb-id", required=True)
    parser.add_argument("--document-id", required=True)
    parser.add_argument("--extract-relations", action="store_true")
    parser.add_argument("--verify-only", action="store_true", help="验证发布并撤销本次导入")
    args = parser.parse_args()
    for value in (args.kb_id, args.document_id):
        if not value.strip() or len(value) > 128 or any(not c.isprintable() for c in value):
            parser.error("库与文档标识须为 1 至 128 个可见字符")
    try:
        config = load_config(args.config, args.env_file)
        index = TxtIndex(config)
        relations = TxtRelations(config) if args.extract_relations else None
    except Exception as error:
        setup_cli_logging("INFO")
        detail = str(error) if type(error) is ValueError and str(error).startswith(("入库配置缺失", "图谱配置缺失")) else ""
        LOGGER.error("stage=config error=%s detail=%s", type(error).__name__, detail)
        return 2
    trace = setup_cli_logging(config.log_level)
    state = replace(demo_state(), task_id=trace, knowledge_base_id=args.kb_id, document_id=args.document_id,
                    filename=args.file.name, document_path=args.file, sample_text="")
    return _run(state, IngestModel(config), TxtPublication(index), relations, verify_only=args.verify_only)


if __name__ == "__main__":
    raise SystemExit(main())
