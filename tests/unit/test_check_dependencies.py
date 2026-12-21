"""覆盖远程探测的配置优先级、状态和日志输出。"""

import logging

import httpx

from app.cli.check_dependencies import check_endpoint, check_model, report
from app.config import DemoConfig, PROJECT_ROOT, load_config


def test_explicit_env_file_does_not_modify_process_env(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("PROBE_TEST_VALUE=file\nPROBE_FILE_ONLY=local\n", encoding="utf-8")
    monkeypatch.setenv("PROBE_TEST_VALUE", "process")
    monkeypatch.delenv("PROBE_FILE_ONLY", raising=False)
    config = load_config(PROJECT_ROOT / "configs/demo.yaml", env_file)

    assert config.environment["PROBE_TEST_VALUE"] == "process"
    assert config.environment["PROBE_FILE_ONLY"] == "local"
    assert "PROBE_FILE_ONLY" not in repr(config)
    assert "PROBE_FILE_ONLY" not in load_config(PROJECT_ROOT / "configs/demo.yaml", None).environment


def test_model_auth_error_logs_only_status(monkeypatch, caplog):
    config = DemoConfig(5, "INFO", {
        "OPENAI_API_BASE": "https://example.invalid/v1",
        "OPENAI_API_KEY_ALI": "test-secret",
        "LLM_DEFAULT_MODEL": "test-model",
    })

    def unauthorized(url, **kwargs):
        assert url == "https://example.invalid/v1/chat/completions"
        assert kwargs["headers"]["Authorization"] == "Bearer test-secret"
        assert kwargs["follow_redirects"] is False
        return httpx.Response(401, text="private-response")

    monkeypatch.setattr(httpx, "post", unauthorized)
    with caplog.at_level(logging.INFO):
        result = report("llm", "OPENAI_API_KEY_ALI", check_model, config, "LLM_DEFAULT_MODEL")
    assert result == "http_401"
    assert "status=http_401" in caplog.text
    assert all(value not in caplog.text for value in (
        "example.invalid", "test-secret", "private-response", "test-model",
    ))


def test_missing_endpoint_and_unsupported_srv():
    config = DemoConfig(5, "INFO", {"MONGO_URL": "mongodb+srv://example.invalid"})
    assert check_endpoint(config, "NEO4J_URI", 7687) == "not_configured"
    assert check_endpoint(config, "MONGO_URL", 27017) == "unsupported_address"
