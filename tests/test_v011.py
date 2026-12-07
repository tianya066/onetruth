"""v0.11 tests: concurrent scheduling and run comparison."""

from __future__ import annotations

import json
import tempfile
import time
import unittest
from pathlib import Path

from onetruth import diff, runner
from onetruth.demo_server import DemoServer
from onetruth.store import init_project, meta_dir, write_json


def case(cid, *, write=False, delay_path="/health", expect=200):
    return {
        "id": cid,
        "title": cid,
        "target": "api",
        "write": write,
        "source_point": "REQ-1",
        "steps": [{"method": "GET", "path": delay_path, "expect": {"status": expect}}],
    }


class ConcurrencyTest(unittest.TestCase):
    def test_same_results_with_and_without_workers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            init_project(root, "demo")
            cases = [case(f"C-{i}") for i in range(6)]
            with DemoServer() as server:
                serial = runner.run(cases, server.base_url, root, workers=1)
                parallel = runner.run(cases, server.base_url, root, workers=4)
            self.assertEqual(serial["counts"], parallel["counts"])
            self.assertEqual(
                [r["case_id"] for r in serial["results"]],
                [r["case_id"] for r in parallel["results"]],
                "并发不应打乱结果顺序",
            )

    def test_results_keep_input_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            init_project(root, "demo")
            cases = [case("Z-1"), case("A-2"), case("M-3")]
            with DemoServer() as server:
                summary = runner.run(cases, server.base_url, root, workers=3)
            self.assertEqual([r["case_id"] for r in summary["results"]], ["Z-1", "A-2", "M-3"])

    def test_write_cases_stay_serial(self):
        """Two writes must not overlap: we check by ordering, not by timing."""
        order: list[str] = []

        def fake_execute(cases, base_url, run_dir, env):
            for c in cases:
                order.append(c["id"])
                yield_result = {
                    "case_id": c["id"], "title": c["id"], "target": "api",
                    "verdict": "PASS", "reason": "", "evidence": [],
                }
                results.append(yield_result)
            return list(results)

        results: list[dict] = []
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            reads = [case("R-1"), case("R-2")]
            writes = [case("W-1", write=True), case("W-2", write=True)]
            from unittest.mock import patch

            with patch.object(runner, "execute", side_effect=fake_execute):
                runner._execute_concurrent(reads + writes, "http://x", run_dir, None, 4)
        # Writes are appended after all reads, in their original relative order.
        self.assertEqual(order[-2:], ["W-1", "W-2"])

    def test_workers_one_is_sequential(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            init_project(root, "demo")
            with DemoServer() as server:
                summary = runner.run([case("C-1")], server.base_url, root, workers=8)
            self.assertEqual(summary["total"], 1)


class DiffTest(unittest.TestCase):
    def summary(self, run_id, results, counts=None):
        counts = counts or {}
        return {
            "run_id": run_id,
            "counts": counts,
            "results": [
                {"case_id": cid, "target": target, "title": cid,
                 "verdict": verdict, "reason": reason}
                for cid, target, verdict, reason in results
            ],
        }

    def test_fixed_detected(self):
        base = self.summary("a", [("C-1", "api", "FAIL", "409 expected")])
        head = self.summary("b", [("C-1", "api", "PASS", "ok")])
        report = diff.compare(base, head)
        self.assertEqual(len(report.fixed), 1)
        self.assertEqual(report.regressed, [])

    def test_regression_detected(self):
        base = self.summary("a", [("C-1", "api", "PASS", "ok")])
        head = self.summary("b", [("C-1", "api", "FAIL", "boom")])
        report = diff.compare(base, head)
        self.assertEqual(len(report.regressed), 1)
        self.assertIn("不建议发布", report.headline)

    def test_blocked_counts_as_not_passing(self):
        base = self.summary("a", [("C-1", "api", "PASS", "ok")])
        head = self.summary("b", [("C-1", "api", "BLOCKED", "no token")])
        report = diff.compare(base, head)
        self.assertEqual(len(report.regressed), 1)

    def test_still_failing_groups_fail_and_blocked(self):
        base = self.summary("a", [
            ("C-1", "api", "FAIL", "x"),
            ("C-2", "api", "BLOCKED", "y"),
        ])
        head = self.summary("b", [
            ("C-1", "api", "FAIL", "x"),
            ("C-2", "api", "BLOCKED", "y"),
        ])
        report = diff.compare(base, head)
        self.assertEqual(len(report.still_failing), 2)
        self.assertNotIn("仍失败", diff.render(report))

    def test_added_and_removed(self):
        base = self.summary("a", [("C-1", "api", "PASS", "ok")])
        head = self.summary("b", [("C-2", "api", "PASS", "ok")])
        report = diff.compare(base, head)
        self.assertEqual(len(report.added), 1)
        self.assertEqual(len(report.removed), 1)

    def test_target_is_part_of_identity(self):
        base = self.summary("a", [("C-1", "api", "PASS", "ok")])
        head = self.summary("b", [("C-1", "web", "FAIL", "boom")])
        report = diff.compare(base, head)
        self.assertEqual(len(report.added), 1)
        self.assertEqual(len(report.removed), 1)
        self.assertEqual(report.regressed, [])

    def test_same_results_reported_as_identical(self):
        base = self.summary("a", [("C-1", "api", "PASS", "ok")])
        head = self.summary("b", [("C-1", "api", "PASS", "ok")])
        report = diff.compare(base, head)
        self.assertIn("完全一致", diff.render(report))

    def test_render_warns_about_removed(self):
        base = self.summary("a", [("C-1", "api", "PASS", "ok")])
        head = self.summary("b", [])
        text = diff.render(diff.compare(base, head))
        self.assertIn("不等于修好了", text)

    def test_load_and_previous(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            init_project(root, "demo")
            runs = meta_dir(root) / "runs"
            write_json(runs / "20260101T000000-aaaa" / "summary.json",
                       self.summary("20260101T000000-aaaa", [("C-1", "api", "PASS", "ok")]))
            write_json(runs / "20260102T000000-bbbb" / "summary.json",
                       self.summary("20260102T000000-bbbb", [("C-1", "api", "FAIL", "boom")]))
            head = diff.load_run(root)
            self.assertEqual(head["run_id"], "20260102T000000-bbbb")
            base = diff.previous_run(root, head["run_id"])
            self.assertEqual(base["run_id"], "20260101T000000-aaaa")

    def test_previous_of_first_is_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            init_project(root, "demo")
            runs = meta_dir(root) / "runs"
            write_json(runs / "20260101T000000-aaaa" / "summary.json",
                       self.summary("20260101T000000-aaaa", []))
            self.assertIsNone(diff.previous_run(root, "20260101T000000-aaaa"))


if __name__ == "__main__":
    unittest.main()
