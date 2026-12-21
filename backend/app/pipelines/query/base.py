"""统一记录问答节点的开始、完成和失败上下文。"""

import logging
from collections.abc import Callable

from .state import QueryState, QueryUpdate

QueryNode = Callable[[QueryState], QueryUpdate]
logger = logging.getLogger(__name__)


def logged_node(name: str, process: QueryNode) -> QueryNode:
    """包装流程节点，日志只记录节点名。"""
    def run(state: QueryState) -> QueryUpdate:
        logger.info("开始节点 %s", name)
        try:
            result = process(state)
        except Exception as error:
            raise RuntimeError(f"问答节点 {name} 失败（{type(error).__name__}）") from error
        logger.info("完成节点 %s", name)
        return result

    return run
