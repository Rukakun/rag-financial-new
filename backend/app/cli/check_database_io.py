"""在独立临时资源中验证远程数据服务读写。"""

import argparse
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

import yaml

from app.adapters import milvus_probe, mongo_probe, neo4j_probe
from app.config import PROJECT_ROOT, DemoConfig, load_config
from app.logging_setup import setup_cli_logging


LOGGER = logging.getLogger("app.cli.check_database_io")


@dataclass
class ProbeRun:
    """单项服务的资源名、阶段和清理结果。"""

    resource: str
    stage: str = "connect"
    cleanup: str = "not_needed"

    def clean(self, action: Callable[[], object]) -> None:
        try:
            action()
        except Exception as error:
            self.cleanup = f"failed_{type(error).__name__}"
        else:
            self.cleanup = "removed"


def run_probes(config: DemoConfig, trace_id: str) -> int:
    """逐项运行，单个依赖失败后仍检查其余服务。"""
    failed = False
    for name, probe in (("mongodb", mongo_probe.probe), ("milvus", milvus_probe.probe),
                        ("neo4j", neo4j_probe.probe)):
        run = ProbeRun(f"demo_probe_{trace_id}")
        started = monotonic()
        error_type = "none"
        try:
            probe(config, run)
        except Exception as error:
            error_type = type(error).__name__
        passed = run.stage == "passed" and run.cleanup == "removed" and error_type == "none"
        failed |= not passed
        LOGGER.log(
            logging.INFO if passed else logging.ERROR,
            "service=%s status=%s stage=%s error=%s cleanup=%s probe_id=%s elapsed_ms=%d",
            name, "passed" if passed else "failed", run.stage, error_type,
            run.cleanup, run.resource, (monotonic() - started) * 1000,
        )
    return int(failed)


def main() -> int:
    logging.basicConfig(handlers=[logging.NullHandler()], force=True)
    parser = argparse.ArgumentParser(description="验证远程数据库读写并清理临时资源")
    parser.add_argument("--config", type=Path, default=PROJECT_ROOT / "configs/demo.yaml")
    parser.add_argument("--env-file", type=Path)
    args = parser.parse_args()
    try:
        config = load_config(args.config, args.env_file)
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError):
        setup_cli_logging("INFO")
        LOGGER.error("stage=config status=invalid_config")
        return 2
    return run_probes(config, setup_cli_logging(config.log_level))


if __name__ == "__main__":
    raise SystemExit(main())
