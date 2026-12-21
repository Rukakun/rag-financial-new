"""通过 MilvusClient 验证临时向量集合。"""

from pymilvus import MilvusClient

from app.config import DemoConfig


def probe(config: DemoConfig, run) -> None:
    env = config.environment
    if not env.get("MILVUS_URL"):
        run.stage = "not_configured"
        return
    run.stage = "connect"
    timeout = config.timeout_seconds
    client = MilvusClient(uri=env["MILVUS_URL"], token=env.get("MILVUS_TOKEN") or "", timeout=timeout)
    name = run.resource
    try:
        run.stage = "create"
        try:
            client.create_collection(name, dimension=2, consistency_level="Strong", timeout=timeout)
            run.stage = "write"
            client.insert(name, [{"id": 1, "vector": [1.0, 0.0]}], timeout=timeout)
            run.stage = "read"
            rows = client.get(name, ids=[1], timeout=timeout, consistency_level="Strong")
            hits = client.search(name, data=[[1.0, 0.0]], limit=1, timeout=timeout,
                                 consistency_level="Strong")
            if not rows or rows[0]["id"] != 1 or not hits[0] or hits[0][0]["id"] != 1:
                raise ValueError("探测向量回读不一致")
        finally:
            run.clean(lambda: client.drop_collection(name, timeout=timeout))
    finally:
        client.close()
    run.stage = "passed"
