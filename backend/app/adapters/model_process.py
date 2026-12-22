"""等待模型子进程时定期复核请求状态，异常时回收子进程。"""

import os
import subprocess
from time import monotonic


def run_model_process(command, payload, timeout, check=None) -> str:
    """输入与输出均使用 UTF-8，异常不包含模型正文和凭据。"""
    if check is not None:
        check()
    deadline = monotonic() + timeout
    environment = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, encoding="utf8", env=environment) as process:
        try:
            data = payload
            while True:
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise TimeoutError("模型子进程超时")
                try:
                    output, _ = process.communicate(data, timeout=min(0.25, remaining))
                    break
                except subprocess.TimeoutExpired:
                    data = None
                    if check is not None:
                        check()
        except BaseException:
            process.kill()
            process.communicate()
            raise
    if process.returncode:
        raise RuntimeError("模型子进程执行失败")
    if check is not None:
        check()
    return output
