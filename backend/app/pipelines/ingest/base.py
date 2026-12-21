"""统一记录入库节点的起止和错误上下文。"""

import logging
from abc import ABC, abstractmethod

from .state import IngestState


logger = logging.getLogger(__name__)


class NodeExecutionError(RuntimeError):
    """保留节点名、任务标识与异常类型，并通过异常链保留原因。"""

    def __init__(self, node_name: str, task_id: str, error_type: str) -> None:
        self.node_name = node_name
        self.task_id = task_id
        super().__init__(f"任务 {task_id} 的节点 {node_name} 失败（{error_type}）")


class NodeBase(ABC):
    """提供节点的统一调用方式。"""

    name: str

    def __call__(self, state: IngestState) -> IngestState:
        logger.info("任务 %s 开始节点 %s", state.task_id, self.name)
        try:
            result = self.process(state)
        except Exception as error:
            raise NodeExecutionError(
                self.name, state.task_id, type(error).__name__
            ) from error
        logger.info("任务 %s 完成节点 %s", state.task_id, self.name)
        return result

    @abstractmethod
    def process(self, state: IngestState) -> IngestState:
        """读取所需字段并返回更新后的状态。"""
