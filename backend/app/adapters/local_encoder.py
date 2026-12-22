"""单个常驻子进程，批间释放锁，允许问答穿插入库。"""

import atexit
import json
import subprocess
from queue import Empty, Queue
from threading import Lock, Thread
from time import monotonic

_lock = Lock()
_process = None
_owner = None


def close():
    global _process
    if _process is not None:
        if _process.poll() is None:
            _process.kill()
        _process.wait()
        _process.stdin.close()
        _process.stdout.close()
        _process = None


atexit.register(close)


def _exchange(process, payload, output):
    try:
        process.stdin.write(payload + "\n")
        process.stdin.flush()
        output.put(json.loads(process.stdout.readline()))
    except (OSError, ValueError):
        output.put(None)


def request(encoder, script, texts, check):
    """轮询访问权限。取消、超时或协议异常后不复用旧管道。"""
    global _process, _owner
    while not _lock.acquire(timeout=0.2):
        if check:
            check()
    try:
        if check:
            check()
        if _process is None or _owner != encoder or _process.poll() is not None:
            close()
            _process = subprocess.Popen(
                [
                    encoder.python,
                    "-X",
                    "utf8",
                    "-u",
                    script,
                    encoder.weights,
                    encoder.device,
                    str(int(encoder.fp16)),
                    str(encoder.batch_size),
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                encoding="utf8",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            _owner = encoder
        output = Queue()
        Thread(target=_exchange, args=(_process, json.dumps(texts), output), daemon=True).start()
        deadline = monotonic() + 600
        while monotonic() < deadline:
            try:
                result = output.get(timeout=0.25)
            except Empty:
                if check:
                    check()
                continue
            if result is None:
                raise RuntimeError("本地 BGE-M3 进程失败，请核对解释器、权重及显存")
            return result
        raise TimeoutError("BGE-M3 编码超时")
    except Exception:
        close()
        raise
    finally:
        _lock.release()
