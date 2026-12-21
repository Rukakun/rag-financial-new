"""将解析器引用的图片转换为有尺寸上限的 PNG。"""

from io import BytesIO
from pathlib import PurePosixPath

from PIL import Image

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
DEFAULT_FIGURES = 5


def image_reference(value: str) -> PurePosixPath:
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or "\\" in value or ":" in value:
        raise ValueError("图像引用超出解析结果")
    if path.suffix.lower() not in {".png", ".jpg", ".jpeg"}:
        raise ValueError("图像格式不支持")
    return path


def as_png(payload: bytes) -> bytes:
    if len(payload) > MAX_IMAGE_BYTES:
        raise ValueError("图像文件过大")
    output = BytesIO()
    with Image.open(BytesIO(payload), formats=("PNG", "JPEG")) as image:
        if image.width * image.height > MAX_IMAGE_PIXELS:
            raise ValueError("图片尺寸超过上限")
        image.thumbnail((1400, 1400))
        image.convert("RGB").save(output, "PNG")
    return output.getvalue()
