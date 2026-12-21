"""验证 P1-01 的离线入库骨架和命令行入口。"""

import subprocess
import sys
import unittest
from dataclasses import replace
from pathlib import Path

from app.pipelines.ingest.base import NodeExecutionError
from app.pipelines.ingest.graph import run_ingest
from app.pipelines.ingest.nodes.j_verify_and_publish import NodeVerifyAndPublish
from app.pipelines.ingest.state import Relation, SimulatedResult, demo_state


BACKEND = Path(__file__).resolve().parents[2] / "backend"
NODE_MODULES = (
    "a_validate_document",
    "b_parse_document",
    "c_clean_content",
    "d_describe_figures",
    "e_split_chunks",
    "f_enrich_metadata",
    "g_generate_embeddings",
    "h_store_indexes",
    "i_extract_relations",
    "j_verify_and_publish",
)


class IngestSkeletonTest(unittest.TestCase):
    def test_each_node_runs_as_a_module(self):
        for module in NODE_MODULES:
            with self.subTest(module=module):
                result = subprocess.run(
                    [sys.executable, "-X", "utf8", "-m", f"app.pipelines.ingest.nodes.{module}"],
                    cwd=BACKEND,
                    capture_output=True,
                    encoding="utf-8",
                    timeout=10,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(result.stdout.startswith("模拟"), result.stdout)
                self.assertEqual(result.stderr, "")

    def test_run_ingest_executes_nodes_in_order(self):
        with self.assertLogs("app.pipelines.ingest.base", level="INFO") as logs:
            run_ingest(demo_state())
        expected = [f"任务 demo-task 完成节点 {module}" for module in NODE_MODULES]
        finished = [
            record.getMessage() for record in logs.records if " 完成节点 " in record.getMessage()
        ]
        self.assertEqual(finished, expected)

    def test_run_ingest_preserves_input_and_builds_simulated_result(self):
        initial = demo_state()
        result = run_ingest(initial)
        for field in ("task_id", "knowledge_base_id", "document_id", "filename", "sample_text"):
            with self.subTest(field=field):
                self.assertEqual(getattr(result, field), getattr(initial, field))
        self.assertFalse(initial.validated)
        self.assertIsNone(initial.simulated_result)
        self.assertTrue(result.validated)
        self.assertEqual(result.indexed_chunk_ids, ("demo-doc-1", "demo-doc-2"))
        self.assertEqual(result.relations[0].chunk_id, "demo-doc-1")
        self.assertEqual(result.chunks[1].text, "图：收入构成")
        self.assertIn("模拟图表说明", result.search_texts[1].text)
        self.assertEqual(result.simulated_result, SimulatedResult(2, 1, simulated=True))
        self.assertEqual(run_ingest(demo_state()), result)

    def test_empty_sample_reports_failed_node_and_stops(self):
        invalid = replace(demo_state(), sample_text=" ")
        with self.assertLogs("app.pipelines.ingest.base", level="INFO") as logs:
            with self.assertRaises(NodeExecutionError) as raised:
                run_ingest(invalid)
        self.assertEqual(raised.exception.node_name, "a_validate_document")
        self.assertEqual(raised.exception.task_id, invalid.task_id)
        self.assertIsInstance(raised.exception.__cause__, ValueError)
        self.assertEqual(len(logs.records), 1)

    def test_publish_rejects_a_relation_without_an_indexed_source(self):
        state = replace(
            demo_state(),
            indexed_chunk_ids=("demo-doc-1",),
            relations=(Relation("青禾银行", "发行", "绿色债券", "demo-doc-2"),),
        )
        with self.assertRaises(NodeExecutionError) as raised:
            NodeVerifyAndPublish()(state)
        self.assertEqual(raised.exception.node_name, "j_verify_and_publish")
        self.assertIsInstance(raised.exception.__cause__, ValueError)
        self.assertIsNone(state.simulated_result)
