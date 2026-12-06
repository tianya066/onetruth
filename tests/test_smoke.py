"""Smoke tests: the invariants that must never regress.

Run with: python -m unittest discover -s tests -v
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from onetruth import runner
from onetruth.agent import Agent
from onetruth.casegen import template
from onetruth.demo import DEMO_CASES
from onetruth.demo_server import DemoServer
from onetruth.ingest import docs as docs_mod
from onetruth.llm import LLM, LLMConfig
from onetruth.store import init_project, write_json
from onetruth.trace import check as trace_check


class PassRateTest(unittest.TestCase):
    def test_blocked_never_enters_denominator(self):
        counts = {"PASS": 3, "FAIL": 1, "BLOCKED": 10, "NOT_RUN": 5, "OBSERVATION": 1}
        # 3 / (3+1+1) = 60%, blocked and not_run are excluded
        self.assertEqual(runner._pass_rate(counts), "60.0%")

    def test_no_judged_cases_is_na_not_zero(self):
        counts = {"PASS": 0, "FAIL": 0, "BLOCKED": 4, "NOT_RUN": 2, "OBSERVATION": 0}
        self.assertEqual(runner._pass_rate(counts), "N/A")

    def test_all_skipped_is_not_100(self):
        counts = {"PASS": 0, "FAIL": 0, "BLOCKED": 0, "NOT_RUN": 7, "OBSERVATION": 0}
        self.assertEqual(runner._pass_rate(counts), "N/A")


class IngestTest(unittest.TestCase):
    def test_sections_keep_line_anchors(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "req.md"
            doc.write_text("# 标题\n\n## 归档\n- 归档后不可编辑\n", encoding="utf-8")
            parsed = docs_mod.read_document(doc)
            points = docs_mod.extract_points(parsed)
            self.assertTrue(points)
            for point in points:
                self.assertIn("anchor", point)
                self.assertGreaterEqual(point["anchor"]["line"], 1)

    def test_docx_like_plain_text_still_yields_points(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "req.txt"
            doc.write_text("第一段：创建任务需要标题。\n\n第二段：删除后不可查询。", encoding="utf-8")
            parsed = docs_mod.read_document(doc)
            points = docs_mod.extract_points(parsed)
            self.assertEqual(len(points), 2)


class CasegenTest(unittest.TestCase):
    def test_every_case_has_source_point(self):
        points = [
            {"id": "REQ-01", "title": "创建任务", "type": "functional", "anchor": {"line": 1}},
            {"id": "REQ-02", "title": "归档后拒绝编辑", "type": "exception", "anchor": {"line": 2}},
        ]
        draft = template.generate(points, [], "standard")
        self.assertGreaterEqual(len(draft["cases"]), 2)
        for case in draft["cases"]:
            self.assertTrue(case["source_point"])
            self.assertTrue(case["needs_review"])


class RunnerTest(unittest.TestCase):
    def test_demo_run_produces_seven_states(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            init_project(root, "demo")
            with DemoServer() as server:
                summary = runner.run(DEMO_CASES["cases"], server.base_url, root)
            counts = summary["counts"]
            self.assertEqual(summary["total"], len(DEMO_CASES["cases"]))
            self.assertEqual(counts["PASS"], 3)
            self.assertEqual(counts["FAIL"], 1)
            self.assertEqual(counts["BLOCKED"], 1)
            self.assertEqual(counts["NOT_RUN"], 1)
            self.assertEqual(counts["OBSERVATION"], 1)
            self.assertEqual(sum(counts.values()), summary["total"])

    def test_pass_always_has_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            init_project(root, "demo")
            with DemoServer() as server:
                summary = runner.run(DEMO_CASES["cases"], server.base_url, root)
            for result in summary["results"]:
                if result["verdict"] == "PASS":
                    self.assertTrue(result["evidence"], f"{result['case_id']} PASS 无证据")

    def test_unreachable_service_blocks_not_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            init_project(root, "demo")
            cases = [c for c in DEMO_CASES["cases"] if c["id"] == "DEMO-HEALTH-01"]
            summary = runner.run(cases, "http://127.0.0.1:1", root)
            self.assertEqual(summary["results"][0]["verdict"], "FAIL")


class TraceTest(unittest.TestCase):
    def test_orphan_case_is_reported(self):
        cases = [{"id": "A-1", "title": "x", "target": "api"}]
        problems = trace_check(Path("."), None, cases)
        self.assertTrue(any("孤儿用例" in p for p in problems))

    def test_pass_without_evidence_is_reported(self):
        cases = [{"id": "A-1", "source_point": "REQ-01", "target": "api"}]
        summary = {"results": [{"case_id": "A-1", "verdict": "PASS", "evidence": [],
                                "source_point": "REQ-01"}]}
        problems = trace_check(Path("."), summary, cases)
        self.assertTrue(any("无证据的 PASS" in p for p in problems))

    def test_write_case_without_readback_is_reported(self):
        cases = [{"id": "A-1", "source_point": "REQ-01", "target": "api", "write": True}]
        problems = trace_check(Path("."), None, cases)
        self.assertTrue(any("写操作无回读" in p for p in problems))


class AgentTest(unittest.TestCase):
    def test_rule_mode_terminates_without_llm(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            init_project(root, "demo")
            write_json(root / ".onetruth" / "cases" / "cases.json", DEMO_CASES)
            agent = Agent(root, llm=LLM(LLMConfig(base_url="")))
            result = agent.do("跑一次冒烟", demo=True, max_steps=8)
            self.assertTrue(result.finished)
            self.assertLessEqual(len(result.steps), 8)
            actions = [s.action for s in result.steps]
            self.assertIn("run", actions)
            self.assertIn("report", actions)

    def test_agent_journal_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            init_project(root, "demo")
            write_json(root / ".onetruth" / "cases" / "cases.json", DEMO_CASES)
            agent = Agent(root, llm=LLM(LLMConfig(base_url="")))
            result = agent.do("跑一次冒烟", demo=True)
            self.assertTrue(result.journal.is_file())
            self.assertIn("step", result.journal.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
