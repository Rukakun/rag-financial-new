"""运行本机 BGE-M3 为检索文本生成 Dense 与 Sparse 编码。"""

import json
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

    batch_size: int = 4  # 模型内部批量

    @classmethod
    def configured(cls, config):
        env = config.environment
        python = env.get("BGE_PYTHON") or sys.executable
        if not env.get("BGE_PYTHON") and (Path(sys.base_prefix) / "Lib/site-packages/FlagEmbedding").is_dir():
            python = str(Path(sys.base_prefix) / "python.exe")
        weights = env.get("BGE_M3_PATH")
        if not weights or not Path(weights, "sparse_linear.pt").is_file():
            raise ValueError("BGE_M3_PATH 需要含稀疏权重的本地模型目录")
        return cls(
            python,
            weights,
            env.get("BGE_DEVICE") or "cuda:0",
            (env.get("BGE_FP16") or "true").lower() in {"1", "true"},
            env.get("BGE_MODEL_ID") or "BAAI/bge-m3",
            min(32, max(1, int(env.get("BGE_BATCH_SIZE") or 4))),
        )

    def encode(self, texts: list[str], *, check=None):
        from app.adapters.local_encoder import request

        rows = []
        for start in range(0, len(texts), 32):
            batch = texts[start : start + 32]
            result = request(self, str(Path(__file__).resolve()), batch, check)
            if len(result) != len(batch):
                raise ValueError("BGE-M3 编码数量不一致")
            rows.extend(validate_row(row) for row in result)
        return tuple(rows)


def validate_row(row):
    dense_raw, sparse_raw = row
    dense = tuple(dense_raw)
    sparse = tuple(sorted((int(key), float(value)) for key, value in sparse_raw.items()))
    if (
        len(dense) != 1024
        or not all(isfinite(value) for value in dense)
        or not sparse
        or not all(key >= 0 and isfinite(value) and value > 0 for key, value in sparse)
    ):
        raise ValueError("BGE-M3 编码无效")
    return dense, sparse


def main():
    """供已有模型环境启动的本机 JSON 入口。"""
    from contextlib import redirect_stdout

    weights, device, fp16, batch = sys.argv[1:]
    stream = sys.stdout
    with redirect_stdout(sys.stderr):
        import torch
        from FlagEmbedding import BGEM3FlagModel

        if device.startswith("cuda") and not torch.cuda.is_available():
            device = "cpu"
        model = None
        for line in sys.stdin:
            texts = json.loads(line)
            while True:
                try:
                    if model is None:
                        model = BGEM3FlagModel(
                            weights,
                            use_fp16=bool(int(fp16)) and device != "cpu",
                            devices=device,
                            local_files_only=True,
                        )
                    result = model.encode(
                        texts,
                        batch_size=int(batch),
                        max_length=2048,
                        return_dense=True,
                        return_sparse=True,
                        return_colbert_vecs=False,
                    )
                    break
                except torch.cuda.OutOfMemoryError:
                    if device == "cpu":
                        raise
                    model, device = None, "cpu"
                    torch.cuda.empty_cache()
            rows = [
                [dense.tolist(), {str(key): float(value) for key, value in sparse.items()}]
                for dense, sparse in zip(result["dense_vecs"], result["lexical_weights"], strict=True)
            ]
            print(json.dumps(rows), file=stream, flush=True)


if __name__ == "__main__":
    main()
