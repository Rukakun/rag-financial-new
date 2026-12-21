"""运行本机 BGE-M3 为检索文本生成 Dense 与 Sparse 编码。"""

import json
import subprocess
import sys
from dataclasses import dataclass
from math import isfinite
from pathlib import Path


@dataclass(frozen=True)
class BgeEncoder:
    python: str  # 安装 FlagEmbedding 的 Python
    weights: str  # 本地模型权重目录
    device: str  # 单设备
    fp16: bool  # 是否使用半精度
    model_id: str  # 与当前词表和权重组合绑定的版本

    @classmethod
    def configured(cls, config):
        env = config.environment
        python = env.get("BGE_PYTHON")
        if not python:
            return None
        weights = env.get("BGE_M3_PATH")
        if not weights or not Path(weights).is_dir():
            raise ValueError("BGE_M3_PATH 需要本地权重目录")
        return cls(python, weights, env.get("BGE_DEVICE") or "cpu",
                   (env.get("BGE_FP16") or "").lower() in {"1", "true"},
                   env.get("BGE_MODEL_ID") or "BAAI/bge-m3")

    def encode(self, texts: list[str]):
        payload = dict(weights=self.weights, device=self.device, fp16=self.fp16, texts=texts)
        result = subprocess.run([self.python, str(Path(__file__).resolve())],
                                input=json.dumps(payload), encoding="utf-8", capture_output=True,
                                timeout=600, check=False)
        if result.returncode:
            raise RuntimeError("本机 BGE-M3 编码失败")
        decoded = json.loads(result.stdout)
        if len(decoded) != len(texts):
            raise ValueError("BGE-M3 编码数量不一致")
        return tuple(validate_row(row) for row in decoded)


def validate_row(row):
    dense_raw, sparse_raw = row
    dense = tuple(dense_raw)
    sparse = tuple(sorted((int(key), float(value)) for key, value in sparse_raw.items()))
    if (len(dense) != 1024 or not all(isfinite(value) for value in dense)
            or not sparse or not all(key >= 0 and isfinite(value) and value > 0 for key, value in sparse)):
        raise ValueError("BGE-M3 编码无效")
    return dense, sparse


def main():
    """供已有模型环境启动的本机 JSON 入口。"""
    from contextlib import redirect_stdout

    source = json.load(sys.stdin)
    with redirect_stdout(sys.stderr):
        from FlagEmbedding import BGEM3FlagModel

        model = BGEM3FlagModel(source["weights"], use_fp16=source["fp16"], devices=source["device"],
                                local_files_only=True)
        result = model.encode(source["texts"], batch_size=8, max_length=2048,
                              return_dense=True, return_sparse=True, return_colbert_vecs=False)
    rows = [[dense.tolist(), {str(key): float(value) for key, value in sparse.items()}]
            for dense, sparse in zip(result["dense_vecs"], result["lexical_weights"], strict=True)]
    json.dump(rows, sys.stdout)


if __name__ == "__main__":
    main()
