"""将本机 HTTP 契约离线导出为 UTF-8 JSON。"""

import argparse
import json
from pathlib import Path

from app.api.main import build_http_app


def main() -> None:
    """生成与运行应用相同的 schema，写入指定文件。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="OpenAPI JSON 文件路径")
    args = parser.parse_args()
    schema = build_http_app().openapi()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(schema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
