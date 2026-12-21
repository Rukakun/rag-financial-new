"""通过 Neo4j Driver 验证临时节点与关系。"""

from neo4j import GraphDatabase, Query

from app.config import DemoConfig


def probe(config: DemoConfig, run) -> None:
    env = config.environment
    uri, user, password = (env.get(key) for key in ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD"))
    if not all((uri, user, password)):
        run.stage = "not_configured"
        return
    if "://" not in uri:
        uri = f"bolt://{uri}"
    run.stage = "connect"
    timeout = config.timeout_seconds
    with GraphDatabase.driver(uri, auth=(user, password), connection_timeout=timeout,
                              connection_acquisition_timeout=timeout) as driver:
        driver.verify_connectivity()
        with driver.session(database=env.get("NEO4J_DATABASE") or None) as session:
            run.stage = "write"
            try:
                session.run(Query(
                    "CREATE (:DemoDependencyProbe {run_id: $id, position: 1})"
                    "-[:DEMO_PROBE_LINK]->(:DemoDependencyProbe {run_id: $id, position: 2})",
                    timeout=timeout,
                ), id=run.resource).consume()
                run.stage = "read"
                record = session.run(Query(
                    "MATCH (:DemoDependencyProbe {run_id: $id, position: 1})"
                    "-[:DEMO_PROBE_LINK]->(:DemoDependencyProbe {run_id: $id, position: 2}) "
                    "RETURN count(*) AS links", timeout=timeout,
                ), id=run.resource).single(strict=True)
                if record["links"] != 1:
                    raise ValueError("探测关系回读不一致")
            finally:
                run.clean(lambda: session.run(Query(
                    "MATCH (n:DemoDependencyProbe {run_id: $id}) "
                    "OPTIONAL MATCH (n)-[r:DEMO_PROBE_LINK]->(:DemoDependencyProbe {run_id: $id}) "
                    "DELETE r, n", timeout=timeout,
                ), id=run.resource).consume())
    run.stage = "passed"
