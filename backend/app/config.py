"""读取 Demo 配置，凭据仅从环境变量或显式指定的本地文件读取。"""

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


def load_config(config_path: Path, env_file: Path | None) -> DemoConfig:
    """读取 YAML 默认值，进程环境覆盖本地文件。"""
    with config_path.open(encoding="utf-8") as stream:
        defaults = yaml.safe_load(stream)
    timeout = float(defaults["probe_timeout_seconds"])
    level = defaults["log_level"]
    model_timeout = float(defaults.get("ingest_model_timeout_seconds", 45))
    if not 0 < model_timeout <= 120:
        raise ValueError("入库模型超时必须在 120 秒以内")
    if not 0 < timeout <= 60 or level not in {"DEBUG", "INFO", "WARNING", "ERROR"}:
        raise ValueError("探测超时或日志级别无效")
    values = {}
    if env_file is not None:
        with env_file.open(encoding="utf-8-sig") as stream:
            values = dotenv_values(stream=stream, interpolate=False)
    return DemoConfig(timeout, level, {**values, **os.environ}, model_timeout)
