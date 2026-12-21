"""提交单份 PDF 至 MinerU，轮询并读取结果 ZIP 内的内容清单。"""

from io import BytesIO
from json import loads
from pathlib import Path
from time import monotonic, sleep
from urllib.parse import urlsplit
from zipfile import ZipFile

from .figure_images import MAX_IMAGE_BYTES, image_reference
from .mineru_content import image_rows

import httpx

BASE = "https://mineru.net/api/v4"
MAX_RESULT = 80 * 1024 * 1024


def data(response):
    response.raise_for_status()
    body = response.json()
    if body.get("code") != 0:
        raise ValueError("MinerU 请求失败")
    return body["data"]


def signed_url(value: str) -> str:
    url = urlsplit(value)
    host = url.hostname or ""
    if (url.scheme != "https" or url.username or url.password or url.port not in (443, None)
            or not (host == "cdn-mineru.openxlab.org.cn" or host.startswith("mineru.")
                    and host.endswith(".aliyuncs.com"))):
        raise ValueError("MinerU 返回无效的传输地址")
    return value


def extract(path: Path, task_id: str, token: str, timeout: float, require_access, max_figures: int):
    deadline = monotonic() + 240
    with httpx.Client(timeout=timeout, follow_redirects=False) as client:
        headers = {"Authorization": f"Bearer {token}"}
        require_access()
        submission = data(client.post(f"{BASE}/file-urls/batch", headers=headers, json={
            "files": [{"name": f"{task_id}.pdf", "data_id": task_id}], "model_version": "vlm",
        }))
        require_access()
        with path.open("rb") as stream:
            client.put(signed_url(submission["file_urls"][0]), content=stream,
                       headers={"Content-Length": str(path.stat().st_size)}).raise_for_status()
        while monotonic() < deadline:
            require_access()
            batch = submission["batch_id"]
            if not isinstance(batch, str) or not all(c.isalnum() or c == "-" for c in batch):
                raise ValueError("MinerU 批次标识无效")
            rows = data(client.get(f"{BASE}/extract-results/batch/{batch}", headers=headers))["extract_result"]
            for row in rows:
                if row.get("data_id") == task_id and row["state"] == "failed":
                    raise ValueError("MinerU 解析失败")
                if row.get("data_id") == task_id and row["state"] == "done":
                    require_access()
                    return download(client, signed_url(row["full_zip_url"]), max_figures)
            sleep(2)
    raise TimeoutError("MinerU 解析超时")


def download(client, url, max_figures):
    result = BytesIO()
    with client.stream("GET", url) as response:
        response.raise_for_status()
        for block in response.iter_bytes():
            if result.tell() + len(block) > MAX_RESULT:
                raise ValueError("MinerU 结果超过大小限制")
            result.write(block)
    with ZipFile(result) as archive:
        files = [member for member in archive.infolist() if member.filename.endswith("_content_list.json")]
        if len(files) != 1 or files[0].file_size > MAX_RESULT:
            raise ValueError("MinerU 内容清单无效")
        member = files[0]
        prefix = member.filename.rpartition("/")[0]

        def read_image(reference):
            name = str(image_reference(reference))
            item = archive.getinfo(f"{prefix}/{name}" if prefix else name)
            if item.file_size > MAX_IMAGE_BYTES:
                raise ValueError("图片超过大小限制")
            return archive.read(item)

        return image_rows(loads(archive.read(member)), read_image, max_figures)
