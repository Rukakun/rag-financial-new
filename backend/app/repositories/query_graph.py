"""基于已授权的 Neo4j 关系，在同库内沿同名实体走一至两跳。"""

from collections import defaultdict
from dataclasses import replace

from .query_sources import Edge, local_hit
from .txt_relations import TxtRelations


def verified_edges(services, rows, years):
    """每条边先核对任务归属、逐字摘录与年份，再加入邻接表。"""
    graph = TxtRelations(services.index.config)
    with services.index.mongo() as db:
        for row in rows:
            services.check()
            if not row.graph_ready or not services.graph_enabled(row.knowledge_base_id):
                continue
            relations = graph.read(row)
            services.check()
            ids = [r.chunk_id for r in relations]
            chunks = db.rag_demo_txt_chunks.find({**row.scope(), "chunk_id": {"$in": ids}})
            sources = {item["chunk_id"]: local_hit(item, 1.0) for item in chunks}
            for relation in relations:
                hit = sources.get(relation.chunk_id)
                if not hit or not relation.quote or relation.quote not in hit.text:
                    continue
                if years and relation.year and relation.year not in years:
                    continue
                edge = Edge(relation.subject, relation.predicate, relation.object_name, hit.key, relation.quote)
                yield row.knowledge_base_id, edge, hit


def paths(edges, entities, hops, limit):
    """双向匹配起点，保留关系原方向及每一跳的来源。"""
    neighbors = defaultdict(list)
    for kb, edge, hit in edges:
        neighbors[kb, edge.subject].append((edge.object_name, edge, hit))
        neighbors[kb, edge.object_name].append((edge.subject, edge, hit))
    results = {}
    for (kb, start), links in list(neighbors.items()):
        if start not in entities:
            continue
        for middle, first, source in links:
            if hops != 2:
                results.setdefault(source.key, replace(source, path=(first,)))
            if hops != 1:
                for end, second, target in neighbors[kb, middle]:
                    if end != start and first != second:
                        results.setdefault(target.key, replace(target, path=(first, second), score=0.5))
                    if len(results) >= limit:
                        break
            if len(results) >= limit:
                return list(results.values())[:limit]
    return list(results.values())
