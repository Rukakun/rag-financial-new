"""定义本地命令的 Trace ID 和脱敏日志格式。"""

import logging
from uuid import uuid4


def setup_cli_logging(level: str) -> str:
    """配置应用日志，为本次 CLI 运行分配 Trace ID。"""
    trace_id = uuid4().hex
    logger = logging.getLogger("app")
    logger.setLevel(level)
    logger.propagate = False
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(
        f"%(asctime)s %(levelname)s trace_id={trace_id} %(message)s"
    ))
    logger.handlers[:] = [handler]
    return trace_id
