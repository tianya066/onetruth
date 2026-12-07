"""v0.9 tests: unified case model and cross-target compilation."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from onetruth import unified


def write(tmp: Path, data) -> Path:
    path = tmp / "cases.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


class LoadTest(unittest.TestCase):
    def test_loads_minimal_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(Path(tmp), {"cases": [{
                "id": "C-1", "title": "t", "source_point": "REQ-1",
                "bindings": {"api": {"steps": [{"method": "GET", "path": "/x"}]}},
            }]})
            cases = unified.load(path)
            self.assertEqual(len(cases), 1)
            self.assertEqual(cases[0].targets, ["api"])

    def test_rejects_missing_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(Path(tmp), {"cases": [{"bindings": {"api": {}}}]})
            with self.assertRaises(unified.UnifiedError):
                unified.load(path)

    def test_rejects_duplicate_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(Path(tmp), {"cases": [
                {"id": "C", "bindings": {"api": {"steps": [{}]}}},
                {"id": "C", "bindings": {"api": {"steps": [{}]}}},
            ]})
            with self.assertRaises(unified.UnifiedError):
                unified.load(path)

    def test_rejects_unknown_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(Path(tmp), {"cases": [{
                "id": "C", "bindings": {"mainframe": {"steps": [{}]}},
            }]})
            with self.assertRaises(unified.UnifiedError):
                unified.load(path)

    def test_rejects_empty_bindings(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(Path(tmp), {"cases": [{"id": "C", "bindings": {}}]})
            with self.assertRaises(unified.UnifiedError):
                unified.load(path)

    def test_missing_file_raises(self):
        with self.assertRaises(unified.UnifiedError):
            unified.load(Path("definitely-not-here.json"))


class CompileTest(unittest.TestCase):
    CASE = unified.UnifiedCase(
        id="C-1",
        title="t",
        source_point="REQ-1",
        targets=["api", "web", "db", "perf", "mp-wechat"],
        bindings={
            "api": {"steps": [{"method": "GET", "path": "/x", "expect": {"status": 200}}]},
            "web": {"steps": [{"action": "click", "locate": {"testid": "a"}}]},
            "db": {"checks": [{"sql": "SELECT 1", "expect": {"min_rows": 1}}]},
            "perf": {"scenario": {"vus": 1, "requests": []}, "thresholds": {}},
            "mp-wechat": {"steps": [{"tool": "open_project_window", "args": {"project": "p"}}]},
        },
    )

    def test_api_projection_keeps_source_point(self):
        native, missing = unified.compile_case(self.CASE, "api")
        self.assertIsNone(missing)
        self.assertEqual(native["target"], "api")
        self.assertEqual(native["source_point"], "REQ-1")
        self.assertEqual(native["steps"][0]["method"], "GET")

    def test_web_projection(self):
        native, _ = unified.compile_case(self.CASE, "web")
        self.assertEqual(native["steps"][0]["action"], "click")

    def test_db_projection(self):
        native, _ = unified.compile_case(self.CASE, "db")
        self.assertIn("checks", native)

    def test_perf_projection(self):
        native, _ = unified.compile_case(self.CASE, "perf")
        self.assertIn("scenario", native)

    def test_mp_projection(self):
        native, _ = unified.compile_case(self.CASE, "mp-wechat")
        self.assertEqual(native["steps"][0]["tool"], "open_project_window")

    def test_undeclared_target_is_reported(self):
        case = unified.UnifiedCase("C", "t", "R", ["api"],
                                   {"api": {"steps": [{"method": "GET", "path": "/"}]}})
        native, missing = unified.compile_case(case, "web")
        self.assertIsNone(native)
        self.assertIn("未声明", missing)

    def test_declared_but_unbound_is_reported(self):
        case = unified.UnifiedCase("C", "t", "R", ["api", "web"],
                                   {"api": {"steps": [{"method": "GET", "path": "/"}]}})
        native, missing = unified.compile_case(case, "web")
        self.assertIsNone(native)
        self.assertIn("没有提供绑定", missing)

    def test_api_without_steps_is_reported(self):
        case = unified.UnifiedCase("C", "t", "R", ["api"], {"api": {"steps": []}})
        native, missing = unified.compile_case(case, "api")
        self.assertIsNone(native)
        self.assertIn("steps", missing)

    def test_mp_step_without_tool_is_reported(self):
        case = unified.UnifiedCase("C", "t", "R", ["mp-wechat"],
                                   {"mp-wechat": {"steps": [{"args": {}}]}})
        native, missing = unified.compile_case(case, "mp-wechat")
        self.assertIsNone(native)
        self.assertIn("tool", missing)

    def test_app_targets_preserve_native_session_and_app_bindings(self):
        case = unified.UnifiedCase(
            "APP-1", "Home", "REQ-APP-1", ["app-android"],
            {"app-android": {
                "package": "org.example.app", "activity": ".MainActivity",
                "session": {"appium:noReset": True},
                "steps": [{"action": "expect_text", "locate": {"accessibility_id": "home"},
                           "value": "Home"}],
            }},
        )
        native, missing = unified.compile_case(case, "app-android")
        self.assertIsNone(missing)
        self.assertEqual(native["package"], "org.example.app")
        self.assertEqual(native["activity"], ".MainActivity")
        self.assertEqual(native["session"]["appium:noReset"], True)

    def test_capture_trace_option_is_preserved_in_ui_binding(self):
        case = unified.UnifiedCase(
            "WEB-TRACE", "trace", "REQ-WEB-1", ["web"],
            {"web": {"capture_trace": True,
                     "steps": [{"action": "expect_visible", "locate": {"testid": "title"}}]}},
        )
        native, missing = unified.compile_case(case, "web")
        self.assertIsNone(missing)
        self.assertTrue(native["capture_trace"])


class PlanTest(unittest.TestCase):
    def cases(self):
        return [
            unified.UnifiedCase("A", "a", "R1", ["api"],
                                {"api": {"steps": [{"method": "GET", "path": "/h"}]}}),
            unified.UnifiedCase("B", "b", "R2", ["api", "web"],
                                {"api": {"steps": [{"method": "GET", "path": "/x"}]},
                                 "web": {"steps": [{"action": "click", "locate": {"testid": "s"}}]}}),
        ]

    def test_implicit_targets_only_project_declared(self):
        rows = unified.plan(self.cases())
        self.assertEqual(len(rows), 3)  # A/api, B/api, B/web
        self.assertEqual(unified.summary(rows)["gaps"], 0)

    def test_explicit_missing_target_becomes_gap(self):
        rows = unified.plan(self.cases(), ["api", "db"])
        gaps = [r for r in rows if r["compiled"] is None]
        self.assertEqual(len(gaps), 2)  # A/db, B/db
        self.assertIn("未声明 db", gaps[0]["missing"])

    def test_render_mentions_gaps(self):
        rows = unified.plan(self.cases(), ["api", "db"])
        text = unified.render_plan(rows)
        self.assertIn("缺口", text)
        self.assertIn("NOT_RUN", text)

    def test_demo_fixture_is_valid(self):
        cases = []
        for item in unified.DEMO_UNIFIED["cases"]:
            cases.append(unified.UnifiedCase(
                id=item["id"], title=item["title"],
                source_point=item.get("source_point"),
                targets=item.get("targets") or list(item["bindings"]),
                bindings=item["bindings"],
                priority=item.get("priority", "P1"),
                type=item.get("type", "functional"),
                write=bool(item.get("write")),
                readback=item.get("readback"),
            ))
        rows = unified.plan(cases)
        self.assertGreaterEqual(len(rows), 6)
        self.assertEqual(unified.summary(rows)["gaps"], 0)


class UnifiedRunnerTest(unittest.TestCase):
    def test_api_only_run_produces_ledger(self):
        from onetruth import unified_runner
        from onetruth.demo_server import DemoServer
        from onetruth.store import init_project

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            init_project(root, "demo")
            case = unified.UnifiedCase(
                "U-1", "健康检查", "REQ-1", ["api"],
                {"api": {"steps": [{"method": "GET", "path": "/health",
                                    "expect": {"status": 200, "json": {"status": "ok"}}}]}},
            )
            with DemoServer() as server:
                summary = unified_runner.run([case], ["api"], root, base_url=server.base_url)
            self.assertEqual(summary["kind"], "unified")
            self.assertEqual(summary["total"], 1)
            self.assertEqual(summary["results"][0]["target"], "api")
            self.assertEqual(summary["results"][0]["verdict"], "PASS")
            self.assertTrue((root / ".onetruth" / "runs" / summary["run_id"] / "summary.json").is_file())

    def test_missing_binding_becomes_not_run(self):
        from onetruth import unified_runner
        from onetruth.store import init_project

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            init_project(root, "demo")
            case = unified.UnifiedCase(
                "U-2", "只有 api 绑定", "REQ-2", ["api", "web"],
                {"api": {"steps": [{"method": "GET", "path": "/health",
                                    "expect": {"status": 200}}]}},
            )
            from onetruth.demo_server import DemoServer
            with DemoServer() as server:
                summary = unified_runner.run([case], ["api", "web"], root, base_url=server.base_url)
            web = [r for r in summary["results"] if r["target"] == "web"][0]
            self.assertEqual(web["verdict"], "NOT_RUN")
            self.assertIn("绑定", web["reason"])


if __name__ == "__main__":
    unittest.main()
