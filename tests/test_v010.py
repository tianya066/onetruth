"""v0.10 tests: chains, browser a11y, team report service."""

from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from onetruth import chain, server as team
from onetruth.store import init_project, write_json


class InterpolateTest(unittest.TestCase):
    def test_replaces_in_string(self):
        self.assertEqual(chain.interpolate("/tasks/{{id}}", {"id": 7}), "/tasks/7")

    def test_recurses_into_structures(self):
        value = {"a": ["{{x}}", {"b": "{{x}}!"}]}
        self.assertEqual(chain.interpolate(value, {"x": "v"}),
                         {"a": ["v", {"b": "v!"}]})

    def test_unknown_variable_raises(self):
        with self.assertRaises(chain.ChainError):
            chain.interpolate("{{nope}}", {})


class ExtractTest(unittest.TestCase):
    def test_dot_path(self):
        self.assertEqual(chain.extract({"a": {"b": 3}}, "$.a.b"), 3)

    def test_index_path(self):
        self.assertEqual(chain.extract({"items": [{"id": 9}]}, "$.items[0].id"), 9)

    def test_missing_key_raises(self):
        with self.assertRaises(chain.ChainError):
            chain.extract({"a": 1}, "$.b")

    def test_bad_prefix_raises(self):
        with self.assertRaises(chain.ChainError):
            chain.extract({}, "a.b")


class ValidateTest(unittest.TestCase):
    def test_rejects_empty(self):
        with self.assertRaises(chain.ChainError):
            chain.validate([])

    def test_rejects_step_without_target(self):
        with self.assertRaises(chain.ChainError):
            chain.validate([{"steps": []}])

    def test_rejects_forward_reference(self):
        with self.assertRaises(chain.ChainError):
            chain.validate([
                {"target": "api", "steps": [{"path": "/{{later}}"}]},
                {"target": "api", "steps": [], "save": {"later": "$.id"}},
            ])

    def test_allows_context_variables(self):
        chain.validate(
            [{"target": "web", "steps": [{"action": "goto", "url": "{{web_base}}"}]}],
            known={"web_base"},
        )


class RunTest(unittest.TestCase):
    def test_pass_chain_captures_and_passes_values(self):
        seen = {}

        def runner(step, variables):
            seen[step["index"] if "index" in step else step.get("title")] = dict(variables)
            if step.get("save"):
                return "PASS", "ok", {"id": 42}, [{"kind": "http"}]
            return "PASS", "ok", {}, []

        result = chain.run([
            {"target": "api", "title": "create", "steps": [{}], "save": {"tid": "$.id"}},
            {"target": "web", "title": "open", "steps": [{"url": "/t/{{tid}}"}]},
        ], runner)
        self.assertEqual(result["verdict"], "PASS")
        self.assertEqual(result["variables"]["tid"], 42)
        self.assertEqual(len(result["steps"]), 2)
        self.assertFalse(result["stopped_early"])

    def test_stops_at_first_non_pass(self):
        calls = []

        def runner(step, variables):
            calls.append(step.get("title"))
            if step.get("title") == "boom":
                return "FAIL", "expected 409 got 200", None, []
            return "PASS", "ok", {}, []

        result = chain.run([
            {"target": "api", "title": "ok", "steps": [{}]},
            {"target": "api", "title": "boom", "steps": [{}]},
            {"target": "api", "title": "never", "steps": [{}]},
        ], runner)
        self.assertEqual(result["verdict"], "FAIL")
        self.assertTrue(result["stopped_early"])
        self.assertEqual(calls, ["ok", "boom"])

    def test_capture_failure_is_fail(self):
        def runner(step, variables):
            return "PASS", "ok", {"no_id": 1}, []

        result = chain.run([
            {"target": "api", "title": "c", "steps": [{}], "save": {"tid": "$.id"}},
        ], runner)
        self.assertEqual(result["verdict"], "FAIL")
        self.assertIn("捕获失败", result["steps"][0]["reason"])

    def test_blocked_step_stops(self):
        def runner(step, variables):
            return "BLOCKED", "缺少 base_url", None, []

        result = chain.run([{"target": "api", "title": "b", "steps": [{}]}], runner)
        self.assertEqual(result["verdict"], "BLOCKED")


class A11yBrowserTest(unittest.TestCase):
    def test_missing_browser_returns_not_run(self):
        from unittest.mock import patch

        from onetruth.adapters import a11y_browser

        with patch.object(a11y_browser, "available", return_value=(False, "no browser")):
            result = a11y_browser.audit("http://127.0.0.1:1")
        self.assertEqual(result["verdict"], "NOT_RUN")
        self.assertIn("no browser", result["reason"])

    def test_axe_path_is_optional(self):
        from onetruth.adapters import a11y_browser

        # No env var -> None; a nonexistent path -> None (never fetch remotely).
        self.assertIsNone(a11y_browser.axe_script())

    def test_severity_mapping(self):
        from onetruth.adapters import a11y_browser

        self.assertEqual(a11y_browser._axe_severity("critical"), "high")
        self.assertEqual(a11y_browser._axe_severity("moderate"), "medium")
        self.assertEqual(a11y_browser._axe_severity(None), "medium")

    @unittest.skipUnless(__import__("onetruth.adapters.a11y_browser", fromlist=["available"]).available()[0],
                         "未安装浏览器")
    def test_browser_audit_finds_contrast_and_aria(self):
        from onetruth.adapters import a11y_browser
        from onetruth.demo_web import WebDemoServer

        with WebDemoServer() as server:
            result = a11y_browser.audit(server.base_url + "/a11y")
        ids = {i["id"] for i in result["issues"]}
        self.assertIn("A11Y-CONTRAST-01", ids)
        self.assertIn("A11Y-ARIAHIDDEN-01", ids)


class TeamServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        init_project(self.root, "team")
        write_json(self.root / ".onetruth" / "runs" / "run-001" / "summary.json", {
            "run_id": "run-001", "kind": "run", "finished_at": "2026-12-07T12:00:00+0800",
            "total": 2, "counts": {"PASS": 1, "FAIL": 1}, "pass_rate": "50.0%",
            "results": [{"case_id": "C-1", "verdict": "PASS", "reason": "ok"}],
        })
        self.view, self.write = "v-token", "w-token"
        self.httpd = team.build_server(team.ServerConfig(
            root=self.root, port=0, view_token=self.view, write_token=self.write))
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        time.sleep(0.2)
        self.base = f"http://127.0.0.1:{self.port}"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def call(self, path, token=None, method="GET", body=None):
        headers = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8")

    def test_health_needs_no_token(self):
        status, body = self.call("/healthz")
        self.assertEqual(status, 200)
        self.assertIn("ok", body)

    def test_read_requires_token(self):
        self.assertEqual(self.call("/api/runs")[0], 401)

    def test_view_token_can_read(self):
        status, body = self.call("/api/runs", self.view)
        self.assertEqual(status, 200)
        self.assertIn("run-001", body)

    def test_view_token_cannot_write(self):
        self.assertEqual(self.call("/api/runs", self.view, "POST", {"run_id": "x", "counts": {}})[0], 401)

    def test_write_token_can_upload(self):
        status, _ = self.call("/api/runs", self.write, "POST",
                              {"run_id": "run-002", "counts": {"PASS": 1}, "total": 1})
        self.assertEqual(status, 201)

    def test_upload_rejects_missing_fields(self):
        self.assertEqual(self.call("/api/runs", self.write, "POST", {"x": 1})[0], 400)

    def test_upload_rejects_bad_json(self):
        req = urllib.request.Request(
            self.base + "/api/runs",
            data=b"not json",
            headers={"Authorization": f"Bearer {self.write}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(req, timeout=5)
            self.fail("should have raised")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 400)

    def test_html_pages_render(self):
        self.assertEqual(self.call("/", self.view)[0], 200)
        self.assertEqual(self.call("/runs/run-001", self.view)[0], 200)

    def test_unknown_run_is_404(self):
        self.assertEqual(self.call("/api/runs/nope", self.view)[0], 404)

    def test_audit_log_records_access(self):
        self.call("/api/runs", self.view)
        path = self.root / ".onetruth" / "team" / "audit.jsonl"
        self.assertTrue(path.is_file())
        self.assertIn("read", path.read_text(encoding="utf-8"))

    def test_loopback_check(self):
        self.assertTrue(team.is_loopback("127.0.0.1"))
        self.assertFalse(team.is_loopback("0.0.0.0"))


class StoreTest(unittest.TestCase):
    def test_file_store_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = team.FileStore(root)
            store.save({"run_id": "r1", "counts": {"PASS": 1}, "total": 1})
            self.assertEqual(store.get("r1")["total"], 1)
            self.assertEqual(len(store.list_runs()), 1)

    def test_postgres_without_driver_is_reported(self):
        try:
            import psycopg  # noqa: F401
            self.skipTest("psycopg 已安装，跳过缺驱动分支")
        except ImportError:
            pass
        with self.assertRaises(RuntimeError) as ctx:
            team.PostgresStore("postgres://localhost/db")
        self.assertIn("psycopg", str(ctx.exception))

    def test_make_store_falls_back_with_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            store, note = team.make_store(Path(tmp), "postgres://localhost/db")
            self.assertIsInstance(store, team.FileStore)
            self.assertIn("回退", note)


if __name__ == "__main__":
    unittest.main()
