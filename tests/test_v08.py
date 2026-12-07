"""v0.8 tests: wechatide bridge and k6 performance adapter."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from onetruth.adapters import miniprogram, perf

TOOLS = {
    "defaults": {"timeoutMs": 20000},
    "tools": [
        {
            "id": "check_wechatide_status",
            "name": "状态",
            "group": "ide",
            "inputSchema": {"skill-version": {"type": "string", "required": False}},
        },
        {
            "id": "open_project_window",
            "name": "打开项目",
            "group": "ide",
            "inputSchema": {"project": {"type": "string", "required": True}},
        },
        {
            "id": "simulator_screenshot",
            "name": "截图",
            "group": "runtime",
            "inputSchema": {
                "project": {"type": "string", "required": True},
                "path": {"type": "string", "required": False},
                "wait": {"type": "number", "required": False},
            },
        },
        {
            "id": "polling_task_result",
            "name": "轮询",
            "group": "ide",
            "inputSchema": {"taskId": {"type": "string", "required": True}},
        },
    ],
}


def make_skill(tmp: Path) -> Path:
    root = tmp / "wechatide-skill"
    (root / "wechatide-tools" / "references").mkdir(parents=True)
    (root / "skill.yaml").write_text("version: 9.9.9\n", encoding="utf-8")
    (root / "wechatide-tools" / "references" / "tools.yaml").write_text(
        json.dumps(TOOLS, ensure_ascii=False), encoding="utf-8"
    )
    return root


class FakeCompleted:
    def __init__(self, stdout: str, returncode: int = 0, stderr: str = ""):
        self.stdout = stdout
        self.returncode = returncode
        self.stderr = stderr


class SkillDiscoveryTest(unittest.TestCase):
    def test_finds_skill_and_parses_tools(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_skill(Path(tmp))
            skill = miniprogram._parse_skill(
                root, root / "wechatide-tools" / "references" / "tools.yaml"
            )
            self.assertEqual(skill.version, "9.9.9")
            self.assertIn("open_project_window", skill.tools)
            self.assertEqual(skill.tools["open_project_window"].required, ["project"])

    def test_missing_skill_returns_none(self):
        # Do not rely on the machine having (or not having) DevTools installed:
        # point discovery at an empty directory and blank the candidate list.
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(miniprogram, "SKILL_CANDIDATES", ()):
            self.assertIsNone(miniprogram.discover_skill(Path(tmp)))


class CallValidationTest(unittest.TestCase):
    def skill(self, tmp: str):
        root = make_skill(Path(tmp))
        return miniprogram._parse_skill(
            root, root / "wechatide-tools" / "references" / "tools.yaml"
        )

    def test_unknown_tool_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = miniprogram.call("nope_tool", {}, skill=self.skill(tmp))
            self.assertEqual(out["kind"], "unknown-tool")
            self.assertIn("不在 tools.yaml", out["error"])

    def test_missing_required_arg_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = miniprogram.call("open_project_window", {}, skill=self.skill(tmp))
            self.assertEqual(out["kind"], "bad-args")
            self.assertIn("project", out["error"])

    def test_unknown_arg_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = miniprogram.call(
                "simulator_screenshot", {"project": "x", "bogus": 1}, skill=self.skill(tmp)
            )
            self.assertEqual(out["kind"], "bad-args")
            self.assertIn("bogus", out["error"])

    def test_success_envelope_is_parsed(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.skill(tmp)
            payload = {"ok": True, "tool": "open_project_window",
                       "result": {"success": True, "winId": "s1"}}
            with patch.object(miniprogram, "_which", return_value="wechatide"), \
                 patch.object(miniprogram.subprocess, "run",
                              return_value=FakeCompleted(json.dumps(payload))):
                out = miniprogram.call("open_project_window", {"project": "x"}, skill=skill)
            self.assertEqual(out["kind"], "ok")
            self.assertEqual(out["data"]["result"]["winId"], "s1")

    def test_error_envelope_is_surfaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.skill(tmp)
            payload = {"ok": False, "errorType": "MCP_TOOL_ERROR",
                       "message": "wait must be a number between 0 and 10"}
            with patch.object(miniprogram, "_which", return_value="wechatide"), \
                 patch.object(miniprogram.subprocess, "run",
                              return_value=FakeCompleted(json.dumps(payload))):
                out = miniprogram.call(
                    "simulator_screenshot", {"project": "x", "wait": 3000}, skill=skill
                )
            self.assertEqual(out["kind"], "tool-error")
            self.assertIn("between 0 and 10", out["error"])

    def test_non_json_output_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = self.skill(tmp)
            with patch.object(miniprogram, "_which", return_value="wechatide"), \
                 patch.object(miniprogram.subprocess, "run",
                              return_value=FakeCompleted("not json at all")):
                out = miniprogram.call("open_project_window", {"project": "x"}, skill=skill)
            self.assertEqual(out["kind"], "parse")


class TaskStateTest(unittest.TestCase):
    def test_pending_task(self):
        env = {"ok": True, "result": {"success": True, "status": "pending",
                                      "taskId": "auth_1", "message": "Waiting"}}
        state, task_id, _ = miniprogram._task_state(env)
        self.assertEqual(state, "pending")
        self.assertEqual(task_id, "auth_1")

    def test_failed_task(self):
        env = {"ok": True, "result": {"success": False, "message": "boom"}}
        state, _, message = miniprogram._task_state(env)
        self.assertEqual(state, "failed")
        self.assertEqual(message, "boom")

    def test_ok_task(self):
        env = {"ok": True, "result": {"success": True, "loginExpired": False}}
        state, _, _ = miniprogram._task_state(env)
        self.assertEqual(state, "ok")


class ImageSniffTest(unittest.TestCase):
    def test_detects_jpeg_and_png(self):
        with tempfile.TemporaryDirectory() as tmp:
            jpg = Path(tmp) / "a.bin"
            jpg.write_bytes(b"\xff\xd8\xff\xe0" + b"0" * 20)
            self.assertEqual(miniprogram.sniff_image(jpg), ".jpg")

            png = Path(tmp) / "b.bin"
            png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 20)
            self.assertEqual(miniprogram.sniff_image(png), ".png")

    def test_normalize_renames_mismatched_extension(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "shot.png"
            path.write_bytes(b"\xff\xd8\xff\xe0" + b"0" * 20)
            final = miniprogram.normalize_image_extension(path)
            self.assertEqual(final.suffix, ".jpg")
            self.assertTrue(final.is_file())
            self.assertFalse(path.exists())

    def test_normalize_keeps_correct_extension(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "shot.png"
            path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 20)
            self.assertEqual(miniprogram.normalize_image_extension(path), path)


class AdapterBehaviourTest(unittest.TestCase):
    def test_case_without_steps_is_blocked(self):
        adapter = miniprogram.MiniprogramAdapter()
        results = adapter.run_cases([{"id": "MP-1", "title": "x", "steps": []}])
        self.assertEqual(results[0]["verdict"], "BLOCKED")

    def test_step_without_tool_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_skill(Path(tmp))
            skill = miniprogram._parse_skill(
                root, root / "wechatide-tools" / "references" / "tools.yaml"
            )
        adapter = miniprogram.MiniprogramAdapter()
        with patch.object(adapter, "status_snapshot") as fake:
            fake.return_value = miniprogram.Status(
                cli="wechatide", skill=skill, logged_in=True, pending=None, detail="ok"
            )
            results = adapter.run_cases(
                [{"id": "MP-2", "title": "x", "steps": [{"args": {}}]}]
            )
        self.assertEqual(results[0]["verdict"], "BLOCKED")
        self.assertIn("未声明 tool", results[0]["reason"])

    def test_pending_step_becomes_blocked(self):
        adapter = miniprogram.MiniprogramAdapter()
        pending = {"ok": True, "result": {"success": True, "status": "pending",
                                          "taskId": "t1", "message": "等待授权"}}
        with patch.object(adapter, "status_snapshot") as fake, \
             patch.object(miniprogram, "call", return_value={"data": pending, "kind": "ok"}):
            fake.return_value = miniprogram.Status(
                cli="wechatide",
                skill=miniprogram.Skill(Path("."), "1.0", {}),
                logged_in=True, pending=None, detail="ok",
            )
            results = adapter.run_cases(
                [{"id": "MP-3", "title": "x",
                  "steps": [{"tool": "open_project_window", "args": {"project": "x"}}]}]
            )
        self.assertEqual(results[0]["verdict"], "BLOCKED")
        self.assertIn("人工处理", results[0]["reason"])


class PerfScriptTest(unittest.TestCase):
    CASES = [{
        "id": "PERF-1",
        "title": "health",
        "scenario": {"vus": 2, "duration": "3s",
                     "requests": [{"method": "GET", "url": "/health", "name": "h"}]},
        "thresholds": {"http_req_duration": ["p(95)<500"]},
    }]

    def test_script_contains_scenario_and_env(self):
        script = perf.build_script(self.CASES)
        self.assertIn("PERF-1", script)
        self.assertIn("__ENV.BASE_URL", script)
        self.assertIn("http_req_duration", script)
        self.assertIn("k6/http", script)

    def test_script_uses_thresholds(self):
        script = perf.build_script(self.CASES)
        self.assertIn("p(95)<500", script)


class PerfEvaluateTest(unittest.TestCase):
    def summary(self, p95=120.0, rate=0.0):
        return {
            "metrics": {
                "http_req_duration": {"values": {"p(95)": p95, "avg": p95 / 2}},
                "http_req_failed": {"values": {"rate": rate}},
            }
        }

    def test_pass_when_thresholds_met(self):
        verdict, reason, metrics = perf.evaluate(
            self.summary(), {"http_req_duration": ["p(95)<500"]}
        )
        self.assertEqual(verdict, "PASS")
        self.assertIn("http_req_duration[p(95)]", metrics)

    def test_fail_when_p95_exceeds(self):
        verdict, reason, _ = perf.evaluate(
            self.summary(p95=900), {"http_req_duration": ["p(95)<500"]}
        )
        self.assertEqual(verdict, "FAIL")
        self.assertIn("900", reason)

    def test_fail_when_error_rate_exceeds(self):
        verdict, _, _ = perf.evaluate(
            self.summary(rate=0.2), {"http_req_failed": ["rate<0.01"]}
        )
        self.assertEqual(verdict, "FAIL")

    def test_missing_metric_is_failure(self):
        verdict, reason, _ = perf.evaluate({}, {"http_req_duration": ["p(95)<500"]})
        self.assertEqual(verdict, "FAIL")
        self.assertIn("没有", reason)

    def test_falls_back_to_checks_rate(self):
        summary = {"metrics": {"checks": {"values": {"rate": 0.95}}}}
        verdict, _, _ = perf.evaluate(summary, None)
        self.assertEqual(verdict, "FAIL")

    def test_unparseable_threshold_is_reported(self):
        verdict, reason, _ = perf.evaluate(self.summary(), {"http_req_duration": ["weird"]})
        self.assertEqual(verdict, "FAIL")

    def test_flat_k6_v2_layout_is_supported(self):
        """k6 v2.x summary is flat: metrics hold stats directly, no `values`."""
        summary = {
            "metrics": {
                "http_req_duration": {"p(95)": 1.2, "avg": 0.9,
                                      "thresholds": {"p(95)<500": False}},
                "http_req_failed": {"rate": 0.0, "thresholds": {"rate<0.01": False}},
            }
        }
        verdict, reason, metrics = perf.evaluate(summary, None)
        self.assertEqual(verdict, "PASS", reason)
        self.assertIn("http_req_duration[p(95)]", metrics)

    def test_breached_threshold_in_summary_is_failure(self):
        """k6 marks a breached threshold as true and exits 99; trust the summary."""
        summary = {
            "metrics": {
                "http_req_duration": {"p(95)": 1.0,
                                      "thresholds": {"p(95)<0.0001": True}},
            }
        }
        verdict, reason, _ = perf.evaluate(summary, None)
        self.assertEqual(verdict, "FAIL")
        self.assertIn("击穿", reason)


class PerfRunTest(unittest.TestCase):
    def test_without_k6_returns_not_run_with_hint(self):
        with patch.object(perf, "available", return_value=(False, "k6 未安装")):
            results = perf.run([{"id": "P-1", "title": "x"}], "http://127.0.0.1:1")
        self.assertEqual(results[0]["verdict"], "NOT_RUN")
        self.assertTrue(results[0]["install"])
        self.assertIn("k6", results[0]["reason"])


if __name__ == "__main__":
    unittest.main()
