"""在独立模型环境运行百炼或本地 BGE 重排。"""

import json
import sys
from pathlib import Path


def rerank(config, query, documents, *, check=None):
    from app.adapters.model_process import run_model_process

    env = config.environment
    local = env.get("RERANK_PROVIDER") == "local"
    payload = {"query": query, "documents": documents, "local": local}
    if local:
        if not Path(env["BGE_RERANKER_LARGE"]).is_dir():
            raise ValueError("本地重排权重目录不可用")
        payload.update(weights=env["BGE_RERANKER_LARGE"], device=env.get("BGE_RERANKER_DEVICE") or "cpu",
                       fp16=str(env.get("BGE_RERANKER_FP16")).lower() in {"true", "1"})
    else:
        payload.update(model=env["TEXT_RERANK_MODEL"], api_key=env["OPENAI_API_KEY_ALI"],
                       instruct=env.get("TEXT_RERANK_INSTRUCT") or "按问题与资料的相关程度排序")
    python = env.get("RERANK_PYTHON") or env.get("BGE_PYTHON")
    module = "FlagEmbedding" if local else "dashscope"
    if not python and (Path(sys.base_prefix) / "Lib/site-packages" / module).is_dir():
        python = str(Path(sys.base_prefix) / "python.exe")
    python = python or sys.executable
    output = run_model_process([python, str(Path(__file__).resolve())], json.dumps(payload), 120, check)
    return json.loads(output)


def score(payload):
    documents = payload["documents"]
    if payload.pop("local"):
        from FlagEmbedding import FlagReranker

        model = FlagReranker(payload["weights"], devices=payload["device"],
                             use_fp16=payload["fp16"], local_files_only=True)
        scores = model.compute_score([[payload["query"], text] for text in documents], normalize=True)
        if isinstance(scores, float):
            scores = [scores]
        return sorted(enumerate(scores), key=lambda pair: -pair[1])
    import dashscope

    result = dashscope.TextReRank.call(**payload, top_n=len(documents))
    if result.status_code != 200:
        raise RuntimeError("重排请求失败")
    return [(row["index"], row["relevance_score"]) for row in result.output.results]


if __name__ == "__main__":
    from contextlib import redirect_stdout

    with redirect_stdout(sys.stderr):
        rows = score(json.load(sys.stdin))
    json.dump(rows, sys.stdout)
