"""Locator chain and adapter tests. These run without a browser."""

from __future__ import annotations

import unittest
import tempfile
from pathlib import Path

from onetruth.adapters import base as adapter_base
from onetruth.adapters.dom import Dom
from onetruth.adapters.web import WebAdapter, browsers_installed
from onetruth.demo_web import DEMO_HTML, LOCATOR_DEMO
from onetruth.locators import Locator, resolve


def dom() -> Dom:
    return Dom(DEMO_HTML)


class LocatorChainTest(unittest.TestCase):
    def test_write_cannot_degrade_to_coordinate(self):
        locator = Locator(x=10, y=20, write=True)
        self.assertEqual(locator.levels(), [])
        self.assertTrue(locator.is_write_blocked())
        result = resolve(locator, dom())
        self.assertFalse(result.ok)
        self.assertIn("坐标", result.reason)

    def test_read_may_degrade_to_coordinate(self):
        locator = Locator(x=10, y=20, write=False)
        self.assertEqual(locator.levels(), ["coordinate"])
        self.assertFalse(locator.is_write_blocked())

    def test_chain_order_is_stable(self):
        locator = Locator(testid="a", role="button", name="b", text="c", css="#d", x=1, y=2)
        self.assertEqual(locator.levels(), ["testid", "role", "text", "css", "coordinate"])

    def test_empty_locator_is_rejected(self):
        result = resolve(Locator(), dom())
        self.assertFalse(result.ok)
        self.assertIn("为空", result.reason)

    def test_degradation_is_reported_not_silent(self):
        locator = Locator(testid="missing-id", text="删除")
        result = resolve(locator, dom())
        self.assertTrue(result.ok)
        self.assertEqual(result.level, "text")
        self.assertTrue(result.degraded)
        self.assertIn("testid", result.skipped)

    def test_text_match_prefers_innermost_element(self):
        # "任务一" is inside <li>, but the surrounding <ul>/<body> also contain it.
        result = resolve(Locator(text="任务一"), dom())
        self.assertTrue(result.ok)
        self.assertEqual(result.node.tag, "li")

    def test_role_and_accessible_name(self):
        result = resolve(Locator(role="textbox", name="名称"), dom())
        self.assertTrue(result.ok)
        self.assertEqual(result.level, "role")
        self.assertEqual(result.node.tag, "input")

    def test_css_id_selector(self):
        result = resolve(Locator(css="#title"), dom())
        self.assertTrue(result.ok)
        self.assertEqual(result.level, "css")
        self.assertEqual(result.node.attrs.get("id"), "title")

    def test_xpath_is_not_supported_by_offline_dom(self):
        result = resolve(Locator(css="//button"), dom())
        self.assertFalse(result.ok)

    def test_all_demo_cases_match_expectations(self):
        tree = dom()
        for spec in LOCATOR_DEMO:
            with self.subTest(spec["id"]):
                locator = Locator.from_dict(spec["locate"])
                result = resolve(locator, tree)
                if spec.get("expect_blocked"):
                    self.assertFalse(result.ok)
                    self.assertIn("坐标", result.reason)
                elif spec.get("expect_level"):
                    self.assertTrue(result.ok, result.reason)
                    self.assertEqual(result.level, spec["expect_level"])
                else:
                    self.assertFalse(result.ok)


class AdapterTest(unittest.TestCase):
    def test_capability_matrix_names_every_target(self):
        caps = adapter_base.capabilities()
        targets = {c.target for c in caps}
        for expected in ("api", "web", "h5", "app-android", "app-ios", "db", "perf", "mp-wechat"):
            self.assertIn(expected, targets)

    def test_unusable_target_yields_a_verdict_not_a_crash(self):
        """Whether the browser is missing or the URL is dead, we return a state."""
        available, _ = WebAdapter.available()
        cases = [{"id": "W-1", "title": "x", "source_point": "REQ-1"}]
        results = WebAdapter().run_cases(cases, "http://127.0.0.1:1")
        self.assertIn(results[0]["verdict"], {"NOT_RUN", "FAIL"})
        self.assertTrue(results[0]["reason"])
        if not available:
            self.assertEqual(results[0]["verdict"], "NOT_RUN")
            self.assertIn("playwright", results[0]["reason"].lower())

    def test_browser_probe_returns_a_reason(self):
        ok, reason = browsers_installed()
        self.assertIsInstance(ok, bool)
        self.assertTrue(reason)

    @unittest.skipUnless(WebAdapter.available()[0], "未安装浏览器，跳过真实浏览器验证")
    def test_real_browser_executes_locator_demo(self):
        from onetruth.demo_web import WebDemoServer

        cases = [
            {
                "id": spec["id"],
                "title": spec["title"],
                "target": "web",
                "source_point": "REQ-web",
                "steps": [{"action": "expect_visible", "locate": spec["locate"]}],
            }
            for spec in LOCATOR_DEMO
        ]
        with WebDemoServer() as server:
            results = WebAdapter().run_cases(cases, server.base_url)
        by_id = {r["case_id"]: r for r in results}

        # Positive locators must pass in a real browser.
        for case_id in ("LOC-TESTID-01", "LOC-TEXT-02", "LOC-ROLE-03",
                        "LOC-CSS-04", "LOC-VISUAL-05"):
            self.assertEqual(by_id[case_id]["verdict"], "PASS", by_id[case_id]["reason"])
        # A write with only coordinates must be refused, not clicked.
        self.assertEqual(by_id["LOC-WRITE-COORD-06"]["verdict"], "BLOCKED")

    @unittest.skipUnless(WebAdapter.available()[0], "未安装浏览器，跳过真实浏览器证据验证")
    def test_real_ui_run_saves_hashed_screenshot_without_trace_by_default(self):
        from onetruth.demo_web import WebDemoServer

        cases = [{
            "id": "UI-EVIDENCE-01", "title": "首页标题可见", "source_point": "REQ-UI-01",
            "steps": [{"action": "expect_visible", "locate": {"testid": "save"}}],
        }]
        with tempfile.TemporaryDirectory() as tmp, WebDemoServer() as server:
            results = WebAdapter().run_cases(cases, server.base_url, evidence_dir=Path(tmp))
            self.assertEqual(results[0]["verdict"], "PASS", results[0]["reason"])
            evidence = results[0]["evidence"]
            shot = next(item for item in evidence if item.get("kind") == "screenshot")
            self.assertTrue(Path(shot["path"]).is_file())
            self.assertEqual(len(shot["sha256"]), 64)
            self.assertFalse(any(item.get("kind") == "playwright-trace" for item in evidence))

    @unittest.skipUnless(WebAdapter.available()[0], "未安装浏览器，跳过真实 Playwright Trace 验证")
    def test_trace_is_created_only_when_explicitly_requested(self):
        from onetruth.demo_web import WebDemoServer

        cases = [{
            "id": "UI-TRACE-01", "title": "页面标题可见", "source_point": "REQ-UI-02",
            "steps": [{"action": "expect_visible", "locate": {"testid": "save"}}],
        }]
        with tempfile.TemporaryDirectory() as tmp, WebDemoServer() as server:
            result = WebAdapter().run_cases(cases, server.base_url, Path(tmp), capture_trace=True)[0]
            self.assertEqual(result["verdict"], "PASS", result["reason"])
            trace = next(item for item in result["evidence"] if item.get("kind") == "playwright-trace")
            self.assertTrue(Path(trace["path"]).is_file())
            self.assertGreater(trace["bytes"], 0)

    @unittest.skipUnless(WebAdapter.available()[0], "未安装浏览器，跳过真实可见性断言")
    def test_expect_visible_fails_for_hidden_element(self):
        from onetruth.demo_web import WebDemoServer

        cases = [{
            "id": "UI-HIDDEN-01", "title": "隐藏按钮不可见", "source_point": "REQ-UI-03",
            "steps": [{"action": "expect_visible", "locate": {"css": "#danger"}}],
        }]
        with WebDemoServer() as server:
            page_url = server.base_url + "/hidden"
            result = WebAdapter().run_cases(cases, page_url)[0]
        self.assertEqual(result["verdict"], "FAIL")

    @unittest.skipUnless(WebAdapter.available()[0], "未安装浏览器，跳过 H5 真实设备档案验证")
    def test_h5_run_saves_mobile_viewport_screenshot(self):
        from onetruth.adapters.h5 import H5Adapter
        from onetruth.demo_web import WebDemoServer

        cases = [{
            "id": "H5-EVIDENCE-01", "title": "移动端任务表单可见", "source_point": "REQ-H5-01",
            "steps": [{"action": "expect_visible", "locate": {"testid": "save"}}],
        }]
        with tempfile.TemporaryDirectory() as tmp, WebDemoServer() as server:
            result = H5Adapter("iphone").run_cases(cases, server.base_url,
                                                    evidence_dir=Path(tmp))[0]
            self.assertEqual(result["verdict"], "PASS", result["reason"])
            self.assertEqual(result["device"], "iphone")
            shot = next(item for item in result["evidence"] if item.get("kind") == "screenshot")
            self.assertTrue(Path(shot["path"]).is_file())


if __name__ == "__main__":
    unittest.main()
