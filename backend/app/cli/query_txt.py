"""在本机查询已发布的 TXT。"""

import argparse
import json
import logging
from pathlib import Path

from app.adapters.ingest_model import IngestModel
from app.config import PROJECT_ROOT, load_config
from app.logging_setup import setup_cli_logging
from app.pipelines.query.txt_answer import answer_txt
from app.repositories.txt_index import TxtIndex
from app.repositories.txt_search import TxtSearch

LOGGER = logging.getLogger(__name__)


def main() -> int:
    """通过明确指定的库查询原文并输出引用定位。"""
    parser = argparse.ArgumentParser(description="查询已发布的 TXT")
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--config", type=Path, default=PROJECT_ROOT / "configs/demo.yaml")
    parser.add_argument("--kb-id", required=True)
    parser.add_argument("--question", required=True)
    args = parser.parse_args()
    if not args.kb_id.strip() or not args.question.strip():
        parser.error("库标识和问题不能为空")
    trace = setup_cli_logging("INFO")
    try:
        config = load_config(args.config, args.env_file)
        result = answer_txt(args.question, {args.kb_id: None}, IngestModel(config), TxtSearch(TxtIndex(config)))
    except Exception as error:
        detail = str(error) if str(error).startswith(("LLM_DEFAULT_MODEL ", "EMBEDDING_MODEL ")) else ""
        LOGGER.error("stage=query error=%s detail=%s", type(error).__name__, detail)
        return 1
    citations = [
        {"n": n, **{key: value for key, value in vars(item).items() if key != "text"}}
        for n, item in enumerate(result.citations, 1)
    ]
    print(json.dumps({"trace_id": trace, "answer": result.answer, "citations": citations},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
