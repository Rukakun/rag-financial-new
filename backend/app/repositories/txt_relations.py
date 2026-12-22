"""在 Neo4j 按任务保存和回读带来源的关系。"""

from dataclasses import asdict

from neo4j import GraphDatabase, Query

from app.config import DemoConfig
from app.pipelines.ingest.state import IngestState, Relation
from app.repositories.txt_index import TxtIndex
from .query_sources import Publication


class TxtRelations:
    """每份文档的关系绑定到同一个任务范围。"""

    def __init__(self, config: DemoConfig):
        self.config = config
        for name in ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD"):
            if not config.environment.get(name):
                raise ValueError(f"图谱配置缺失（{name}）")

    def _run(self, query: str, **parameters):
        env = self.config.environment
        uri = env["NEO4J_URI"]
        if "://" not in uri:
            uri = f"bolt://{uri}"
        timeout = self.config.timeout_seconds
        with GraphDatabase.driver(
            uri, auth=(env["NEO4J_USER"], env["NEO4J_PASSWORD"]),
            connection_timeout=timeout, connection_acquisition_timeout=timeout,
        ) as driver, driver.session(database=env.get("NEO4J_DATABASE") or None) as session:
            result = session.run(Query(query, timeout=timeout), **parameters)
            records = result.data()
            result.consume()
            return records

    def stage(self, state: IngestState, relations: tuple[Relation, ...]) -> None:
        """保存关系及来源切片，范围保留在实体和边上。"""
        scope = TxtIndex.scope(state)
        for start in range(0, len(relations), 128):
            self._run("""
                UNWIND $rows AS row
                MERGE (s:RagDemoTxtEntity {task_id: $task_id, knowledge_base_id: $knowledge_base_id,
                                            document_id: $document_id, name: row.subject})
                MERGE (o:RagDemoTxtEntity {task_id: $task_id, knowledge_base_id: $knowledge_base_id,
                                            document_id: $document_id, name: row.object_name})
                CREATE (s)-[:RAG_DEMO_TXT_FACT {
                    task_id: $task_id, knowledge_base_id: $knowledge_base_id, document_id: $document_id,
                    predicate: row.predicate, chunk_id: row.chunk_id, quote: row.quote, year: row.year, page: row.page, section: row.section
                }]->(o)
            """, rows=[asdict(row) for row in relations[start:start + 128]], **scope)

    def read(self, state: IngestState | Publication) -> tuple[Relation, ...]:
        """回读该任务的完整关系和对应证据。"""
        rows = self._run("""
            MATCH (s:RagDemoTxtEntity)-[r:RAG_DEMO_TXT_FACT]->(o:RagDemoTxtEntity)
            WHERE r.task_id = $task_id AND r.knowledge_base_id = $knowledge_base_id
                  AND r.document_id = $document_id
            RETURN s.name AS subject, r.predicate AS predicate, o.name AS object_name,
                   r.chunk_id AS chunk_id, r.quote AS quote, r.year AS year, r.page AS page, r.section AS section
        """, **TxtIndex.scope(state))
        return tuple(Relation(**row) for row in rows)

    def drop_staging(self, state: IngestState) -> None:
        """清理该任务专有的实体及边。"""
        self._run("""
            MATCH (n:RagDemoTxtEntity {task_id: $task_id, knowledge_base_id: $knowledge_base_id,
                                        document_id: $document_id})
            DETACH DELETE n
        """, **TxtIndex.scope(state))
