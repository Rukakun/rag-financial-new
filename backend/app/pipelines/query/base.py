"""统一记录问答节点的开始、完成和失败上下文。"""

import logging
from time import perf_counter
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


def timed(name, node):
    """用墙钟时间记录节点，保留权限异常类型。"""
    def execute(state):
        start = perf_counter()
        update = node(state)
        elapsed = round((perf_counter() - start) * 1000, 2)
        logger.info("节点 %s 完成，耗时 %.2f ms", name, elapsed)
        return {**update, "node_ms": {**state.get("node_ms", {}), name: elapsed}}

    return execute
