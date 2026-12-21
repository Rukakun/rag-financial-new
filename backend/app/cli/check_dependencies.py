"""探测远程依赖，日志仅输出白名单字段与失败类别。"""

import argparse
import logging
import socket
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit

import httpx
import yaml

from app.config import PROJECT_ROOT, DemoConfig, load_config
from app.logging_setup import setup_cli_logging


LOGGER = logging.getLogger("app.cli.check_dependencies")
OK = {"api_ok", "tcp_reachable"}


def check_endpoint(config: DemoConfig, variable: str, default_port: int) -> str:
    """检查服务端口；认证和读写由各服务的集成验证覆盖。"""
    address = config.environment.get(variable)
    if not address:
        return "not_configured"
    try:
        parsed = urlsplit(address if "://" in address else f"//{address}")
        if parsed.scheme == "mongodb+srv" or "," in parsed.netloc.rsplit("@", 1)[-1]:
            return "unsupported_address"
        if not parsed.hostname:
            return "invalid_url"
        port = parsed.port or {"https": 443, "http": 80}.get(parsed.scheme, default_port)
        with socket.create_connection((parsed.hostname, port), config.timeout_seconds):
            return "tcp_reachable"
    except socket.gaierror:
        return "dns_error"
    except TimeoutError:
        return "timeout"
    except OSError:
        return "connection_error"
    except ValueError:
        return "invalid_url"


def check_model(config: DemoConfig, model_var: str, *, embedding: bool = False) -> str:
    """使用合成文本验证指定模型可调用。"""
    base = config.environment.get("OPENAI_API_BASE")
    key = config.environment.get("OPENAI_API_KEY_ALI")
    model = config.environment.get(model_var)
    if not all((base, key, model)):
        return "not_configured"

    endpoint = "embeddings" if embedding else "chat/completions"
    body = {"model": model, "input": "ping"} if embedding else {
        "model": model, "messages": [{"role": "user", "content": "Reply OK."}],
        "max_tokens": 8,
    }
    try:
        url = httpx.URL(base)
        if url.scheme != "https" or not url.host or url.userinfo or url.query or url.fragment:
            return "invalid_url"
        response = httpx.post(
            f"{str(url).rstrip('/')}/{endpoint}", json=body,
            headers={"Authorization": f"Bearer {key}"},
            follow_redirects=False, timeout=config.timeout_seconds,
        )
        if not response.is_success:
            return f"http_{response.status_code}"
        if embedding:
            valid = bool(response.json()["data"][0]["embedding"])
        else:
            valid = isinstance(response.json()["choices"][0]["message"], dict)
        return "api_ok" if valid else "invalid_response"
    except httpx.InvalidURL:
        return "invalid_url"
    except httpx.TimeoutException:
        return "timeout"
    except httpx.RequestError:
        return "connection_error"
    except (ValueError, KeyError, IndexError, TypeError):
        return "invalid_response"


def run_checks(config: DemoConfig) -> int:
    """按固定顺序报告各项状态并返回 CLI 退出码。"""
    started = monotonic()
    results = [
        report("llm", "OPENAI_API_BASE,OPENAI_API_KEY_ALI,LLM_DEFAULT_MODEL",
               check_model, config, "LLM_DEFAULT_MODEL"),
        report("embedding", "OPENAI_API_BASE,OPENAI_API_KEY_ALI,EMBEDDING_MODEL",
               check_model, config, "EMBEDDING_MODEL", embedding=True),
    ]
    for name, variable, port in (
        ("mongodb", "MONGO_URL", 27017),
        ("milvus", "MILVUS_URL", 19530),
        ("neo4j", "NEO4J_URI", 7687),
        ("mineru", "MINERU_BASE_URL", 443),
        ("minio", "MINIO_ENDPOINT", 9000),
        ("mcp", "MCP_DASHSCOPE_BASE_URL", 443),
    ):
        results.append(report(name, variable, check_endpoint, config, variable, port))
    good = sum(result in OK for result in results)
    LOGGER.info("stage=summary passed=%s total=%s elapsed_ms=%d", good, len(results),
                (monotonic() - started) * 1000)
    return int(good != len(results))


def report(name, variables, check, *args, **kwargs):
    """仅记录服务名、配置变量名、状态和单调钟耗时。"""
    started = monotonic()
    result = check(*args, **kwargs)
    LOGGER.info("stage=probe service=%s variables=%s status=%s elapsed_ms=%d",
                name, variables, result, (monotonic() - started) * 1000)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="探测 Demo 已配置依赖")
    parser.add_argument("--config", type=Path, default=PROJECT_ROOT / "configs/demo.yaml")
    parser.add_argument("--env-file", type=Path, help="显式指定本地 .env 文件")
    args = parser.parse_args()
    try:
        config = load_config(args.config, args.env_file)
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError):
        setup_cli_logging("INFO")
        LOGGER.error("stage=config status=invalid_config")
        return 2
    setup_cli_logging(config.log_level)
    return run_checks(config)


if __name__ == "__main__":
    raise SystemExit(main())
