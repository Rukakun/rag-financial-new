"""通过 PyMongo 验证临时集合的读写。"""

from pymongo import MongoClient

from app.config import DemoConfig


def probe(config: DemoConfig, run) -> None:
    env = config.environment
    if not env.get("MONGO_URL") or not env.get("MONGO_DB_NAME"):
        run.stage = "not_configured"
        return
    run.stage = "connect"
    with MongoClient(env["MONGO_URL"], timeoutMS=int(config.timeout_seconds * 1000)) as client:
        client.admin.command("ping")
        database = client[env["MONGO_DB_NAME"]]
        collection = database[run.resource]
        run.stage = "write"
        try:
            collection.insert_one({"_id": run.resource, "value": 1})
            run.stage = "read"
            if collection.find_one({"_id": run.resource}) != {"_id": run.resource, "value": 1}:
                raise ValueError("探测文档回读不一致")
        finally:
            run.clean(lambda: database.drop_collection(run.resource))
    run.stage = "passed"
