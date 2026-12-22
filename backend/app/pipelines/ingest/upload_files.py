"""以服务器任务 ID 保存原件，并按上传的实际字节计数。"""

from hashlib import sha256
from pathlib import Path
from typing import BinaryIO

MAX_SIZE = 52_428_800


class UploadTooLarge(Exception):
    """原件超过大小上限。"""


def original_path(root: Path, task_id: str, filename: str = "file.txt") -> Path:
    """原件路径只接受由服务端生成的任务标识。"""
    if len(task_id) != 32 or any(char not in "0123456789abcdef" for char in task_id):
        raise ValueError("无效任务标识")
    suffix = Path(filename).suffix.lower()
    if suffix not in {".txt", ".md", ".markdown", ".json", ".jsonl", ".pdf"}:
        raise ValueError("文件类型无效")
    return root / (task_id + suffix)


def figure_path(root: Path, task_id: str, asset_id: str) -> Path:
    directory = original_path(root, task_id).with_suffix(".assets")
    if len(asset_id) != 32 or any(char not in "0123456789abcdef" for char in asset_id):
        raise ValueError("无效原图标识")
    return directory / (asset_id + ".png")


def save_original(source: BinaryIO, path: Path) -> str:
    digest = sha256()
    size = 0
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as target:
            while block := source.read(1024 * 1024):
                size += len(block)
                if size > MAX_SIZE:
                    raise UploadTooLarge
                digest.update(block)
                target.write(block)
        return digest.hexdigest()
    except Exception:
        path.unlink(missing_ok=True)
        raise
