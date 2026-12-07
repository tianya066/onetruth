"""Tooling tests: doctor, status, self-eval and the MCP surface."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from onetruth import doctor, evaluate, mcp_server, status
from onetruth.demo import DEMO_CASES
from onetruth.store import init_project, write_json


class DoctorTest(unittest.TestCase):
    def test_json_shape(self):
        payload = json.loads(doctor.as_json(doctor.collect()))
        self.assertIn("ready", payload)
        self.assertIn("counts", payload)
        self.assertEqual(payload["counts"]["ok"] + payload["counts"]["degraded"]
                         + payload["counts"]["blocked"], len(payload["checks"]))

    def test_every_degraded_item_has_actionable_hint(self):
        checks = doctor.collect()
        for check in checks:
            if check.status != doctor.OK:
                self.assertTrue(check.affects, f"{check.item} 未说明影响")
                self.assertTrue(check.hint, f"{check.item} 未给处理建议")
                self.assertTrue(check.install_command(), f"{check.item} 未给安装命令")

    def test_render_mentions_install_command(self):
        text = doctor.render(doctor.collect())
        self.assertIn("安装:", text)


class EvaluateTest(unittest.TestCase):
    def test_chinese_number_parser(self):
        self.assertEqual(evaluate._cn_number("十六"), 16)
        self.assertEqual(evaluate._cn_number("十"), 10)
        self.assertEqual(evaluate._cn_number("九"), 9)
        self.assertEqual(evaluate._cn_number("二十"), 20)
        self.assertEqual(evaluate._cn_number("16"), 16)

    def test_release_count_matches_readme(self):
        result = evaluate.check_release_count()
        self.assertTrue(result.ok, result.detail)

    def test_prompts_registry_ships_with_the_package(self):
        """Regression: registry.json was once left out of package-data."""
        from onetruth.prompts import PROMPT_DIR, load_registry

        self.assertTrue((PROMPT_DIR / "registry.json").is_file())
        self.assertTrue(load_registry().get("prompts"))

    def test_eval_sets_ship_with_the_package(self):
        """Regression: evals/ lived only in the repo, so installed skillopt had no rubric."""
        from onetruth.skillopt import EVAL_DIR, load_cases

        for name in ("agent_plan", "triage", "casegen"):
            self.assertTrue((EVAL_DIR / name / "golden.jsonl").is_file(), name)
            self.assertGreaterEqual(len(load_cases(name)), 5, name)

    def test_installed_mode_skips_repo_only_checks(self):
        self.assertIn(evaluate.check_docs().ok, (True,))

    def test_all_checks_pass_in_repo(self):
        results = evaluate.run_all(None)
        failed = [r for r in results if not r.ok]
        self.assertEqual(failed, [], f"自检失败: {[r.detail for r in failed]}")

    def test_prompt_guard_requires_ban_words(self):
        result = evaluate.check_casegen()
        self.assertTrue(result.ok, result.detail)


class StatusTest(unittest.TestCase):
    def test_status_on_demo_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            init_project(root, "demo")
            write_json(root / ".onetruth" / "cases" / "cases.json", DEMO_CASES)
            state = status.gather(root)
            self.assertEqual(state["cases"], len(DEMO_CASES["cases"]))
            self.assertIsNone(state["last_run"])
            self.assertIn("追溯链", status.render(state))

    def test_status_json_is_parseable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            init_project(root, "demo")
            payload = json.loads(status.as_json(status.gather(root)))
            self.assertEqual(payload["root"], str(root))


class McpSurfaceTest(unittest.TestCase):
    def test_initialize_advertises_three_capabilities(self):
        resp = mcp_server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        caps = resp["result"]["capabilities"]
        self.assertIn("tools", caps)
        self.assertIn("resources", caps)
        self.assertIn("prompts", caps)

    def test_tools_list_covers_expected_tools(self):
        resp = mcp_server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = {t["name"] for t in resp["result"]["tools"]}
        for expected in ("ott_doctor", "ott_run", "ott_secure", "ott_trace", "ott_do"):
            self.assertIn(expected, names)

    def test_prompts_get_rejects_unknown(self):
        resp = mcp_server.handle({
            "jsonrpc": "2.0", "id": 3, "method": "prompts/get",
            "params": {"name": "nope", "arguments": {}},
        })
        self.assertIn("error", resp)

    def test_prompt_text_forbids_verdicts(self):
        resp = mcp_server.handle({
            "jsonrpc": "2.0", "id": 4, "method": "prompts/get",
            "params": {"name": "ott_triage_failure", "arguments": {}},
        })
        text = resp["result"]["messages"][0]["content"]["text"]
        self.assertIn("不要输出", text)

    def test_unknown_method_is_an_error(self):
        resp = mcp_server.handle({"jsonrpc": "2.0", "id": 5, "method": "nope"})
        self.assertIn("error", resp)


if __name__ == "__main__":
    unittest.main()
