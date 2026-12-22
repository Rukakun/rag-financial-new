"""统一读取 Demo 配置、项目环境文件和进程变量。"""

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from dotenv import dotenv_values


PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class DemoConfig:
    """依赖探测使用的配置。"""

    timeout_seconds: float
    log_level: str
    environment: dict[str, str | None] = field(repr=False)
    ingest_model_timeout_seconds: float = 45.0


def _read_environment(env_file: Path | None) -> dict[str, str | None]:
    """显式文件独立使用，避免测试环境混入默认库的凭据。"""
    override = os.environ.get("RAG_DEMO_ENV_FILE")
    if env_file is None and override:
        env_file = Path(override)
    path = env_file if env_file is not None else PROJECT_ROOT / ".env"
    try:
        with path.open(encoding="utf-8-sig") as stream:
            values = dotenv_values(stream=stream, interpolate=False)
    except FileNotFoundError:
        if env_file is not None:
            raise
        values = {}
    return {**values, **os.environ}


def load_config(config_path: Path, env_file: Path | None = None) -> DemoConfig:
    """读取 YAML 默认值，进程环境覆盖所选文件。"""
    with config_path.open(encoding="utf-8") as stream:
        defaults = yaml.safe_load(stream)
    timeout = float(defaults["probe_timeout_seconds"])
    level = defaults["log_level"]
    model_timeout = float(defaults.get("ingest_model_timeout_seconds", 45))
    if not 0 < model_timeout <= 120:
        raise ValueError("入库模型超时必须在 120 秒以内")
    if not 0 < timeout <= 60 or level not in {"DEBUG", "INFO", "WARNING", "ERROR"}:
        raise ValueError("探测超时或日志级别无效")
    return DemoConfig(timeout, level, _read_environment(env_file), model_timeout)
