"""验证单服务失败时继续探测，并保留独立的清理结果。"""

import logging

from app.cli import check_database_io as cli
from app.config import DemoConfig


def test_failed_probe_preserves_cleanup_and_continues(monkeypatch, caplog):
    def fail():
        raise OSError("sensitive details")

    def failed_probe(config, run):
        run.stage = "write"
        try:
            fail()
        finally:
            run.clean(fail)

    def passing_probe(config, run):
        run.clean(lambda: None)
        run.stage = "passed"

    monkeypatch.setattr(cli.mongo_probe, "probe", failed_probe)
    monkeypatch.setattr(cli.milvus_probe, "probe", passing_probe)
    monkeypatch.setattr(cli.neo4j_probe, "probe", passing_probe)
    with caplog.at_level(logging.INFO):
        assert cli.run_probes(DemoConfig(5, "INFO", {}), "sample") == 1
    assert "service=mongodb status=failed stage=write error=OSError cleanup=failed_OSError" in caplog.text
    assert "service=milvus status=passed" in caplog.text
    assert "service=neo4j status=passed" in caplog.text
    assert "sensitive details" not in caplog.text
