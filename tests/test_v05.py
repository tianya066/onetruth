"""v0.5 tests: DB read-only gate, accessibility rules, H5/mini-program adapters."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from onetruth import accessibility
from onetruth.adapters import base as adapter_base
from onetruth.adapters.db import DBAdapter, ReadOnlyViolation, assert_read_only, sqlite_path
from onetruth.adapters.h5 import DEVICES, H5Adapter
from onetruth.adapters.miniprogram import MiniprogramAdapter
from onetruth.adapters.dom import Dom
from onetruth.demo_db import DEMO_CASES, build
from onetruth.demo_web import A11Y_DEMO_HTML


class ReadOnlyGateTest(unittest.TestCase):
    def test_select_is_allowed(self):
        self.assertTrue(assert_read_only("SELECT 1"))

    def test_with_is_allowed(self):
        self.assertTrue(assert_read_only("WITH x AS (SELECT 1) SELECT * FROM x"))

    def test_pragma_is_allowed(self):
        self.assertTrue(assert_read_only("PRAGMA table_info(users)"))

    def test_delete_is_refused(self):
        with self.assertRaises(ReadOnlyViolation):
            assert_read_only("DELETE FROM users")

    def test_update_is_refused(self):
        with self.assertRaises(ReadOnlyViolation):
            assert_read_only("UPDATE users SET status='x'")

    def test_drop_is_refused(self):
        with self.assertRaises(ReadOnlyViolation):
            assert_read_only("DROP TABLE users")

    def test_insert_hidden_after_select_prefix_is_refused(self):
        with self.assertRaises(ReadOnlyViolation):
            assert_read_only("SELECT 1; INSERT INTO users VALUES (9,'x','y')")

    def test_comment_does_not_bypass(self):
        with self.assertRaises(ReadOnlyViolation):
            assert_read_only("SELECT 1 /* harmless */ ; DELETE FROM users")


class DemoDbTest(unittest.TestCase):
    def test_demo_finds_the_two_planted_defects(self):
        path = build()
        results = DBAdapter(f"sqlite:///{path.as_posix()}").run_cases(DEMO_CASES)
        by_id = {r["case_id"]: r for r in results}
        self.assertEqual(by_id["DB-DUP-01"]["verdict"], "FAIL")
        self.assertEqual(by_id["DB-ORPHAN-02"]["verdict"], "FAIL")
        self.assertEqual(by_id["DB-SUM-03"]["verdict"], "PASS")
        self.assertEqual(by_id["DB-READONLY-04"]["verdict"], "BLOCKED")

    def test_database_is_actually_unchanged_after_write_attempt(self):
        import sqlite3

        path = build()
        before = sqlite3.connect(path).execute("SELECT COUNT(*) FROM users").fetchone()[0]
        DBAdapter(f"sqlite:///{path.as_posix()}").run_cases(DEMO_CASES)
        after = sqlite3.connect(path).execute("SELECT COUNT(*) FROM users").fetchone()[0]
        self.assertEqual(before, after)

    def test_missing_file_is_blocked_not_crashed(self):
        results = DBAdapter("sqlite:///definitely/not/here.db").run_cases(DEMO_CASES[:1])
        self.assertEqual(results[0]["verdict"], "BLOCKED")

    def test_mysql_dsn_is_not_run_with_hint(self):
        results = DBAdapter("mysql://u:p@host/db").run_cases(DEMO_CASES[:1])
        self.assertEqual(results[0]["verdict"], "NOT_RUN")
        self.assertIn("驱动", results[0]["reason"])

    def test_sqlite_path_forms(self):
        # Compare as Path objects: str(Path) normalizes separators per platform.
        self.assertEqual(sqlite_path("sqlite:///C:/x.db"), Path("C:/x.db"))
        self.assertEqual(sqlite_path("sqlite:///./a.db"), Path("./a.db"))
        self.assertEqual(sqlite_path("plain.db"), Path("plain.db"))


class AccessibilityTest(unittest.TestCase):
    def issues(self, html: str) -> dict[str, accessibility.Issue]:
        return {i.id: i for i in accessibility.check(Dom(html))}

    def test_demo_page_hits_every_rule(self):
        found = self.issues(A11Y_DEMO_HTML)
        for expected in ("A11Y-LANG-01", "A11Y-IMG-01", "A11Y-LABEL-01",
                         "A11Y-NAME-01", "A11Y-HEAD-01", "A11Y-ROLE-01"):
            self.assertIn(expected, found, f"未命中 {expected}")

    def test_clean_page_has_no_issues(self):
        html = """<html lang="zh-CN"><body>
        <h1>标题</h1><img alt="图" src="x.png">
        <label for="a">名称</label><input id="a">
        <button>保存</button></body></html>"""
        self.assertEqual(accessibility.check(Dom(html)), [])

    def test_label_for_satisfies_control(self):
        html = '<html lang="zh"><body><label for="q">搜索</label><input id="q"></body></html>'
        ids = {i.id for i in accessibility.check(Dom(html))}
        self.assertNotIn("A11Y-LABEL-01", ids)

    def test_aria_label_satisfies_control(self):
        html = '<html lang="zh"><body><input aria-label="搜索"></body></html>'
        ids = {i.id for i in accessibility.check(Dom(html))}
        self.assertNotIn("A11Y-LABEL-01", ids)

    def test_heading_order_only_reports_once(self):
        html = "<html lang='zh'><body><h1>a</h1><h4>b</h4><h6>c</h6></body></html>"
        heads = [i for i in accessibility.check(Dom(html)) if i.id == "A11Y-HEAD-01"]
        self.assertEqual(len(heads), 1)


class H5AdapterTest(unittest.TestCase):
    def test_device_profiles_have_touch(self):
        for name, profile in DEVICES.items():
            self.assertTrue(profile["has_touch"], f"{name} 没有 touch")
            self.assertIn("viewport", profile)

    def test_unknown_device_is_rejected(self):
        with self.assertRaises(ValueError):
            H5Adapter("nokia3310")

    def test_missing_browser_returns_not_run(self):
        available, _ = H5Adapter.available()
        results = H5Adapter("iphone").run_cases(
            [{"id": "H-1", "title": "x", "source_point": "REQ-h5"}],
            "http://127.0.0.1:1",
        )
        self.assertIn(results[0]["verdict"], {"NOT_RUN", "FAIL"})
        if not available:
            self.assertEqual(results[0]["verdict"], "NOT_RUN")

    @unittest.skipUnless(H5Adapter.available()[0], "未安装浏览器")
    def test_real_h5_runs_in_mobile_viewport(self):
        from onetruth.demo_web import WebDemoServer

        cases = [{
            "id": "H-REAL-1",
            "title": "移动视口下按钮可见",
            "target": "h5",
            "source_point": "REQ-h5",
            "steps": [{"action": "expect_visible", "locate": {"testid": "save"}}],
        }]
        with WebDemoServer() as server:
            results = H5Adapter("iphone").run_cases(cases, server.base_url)
        self.assertEqual(results[0]["verdict"], "PASS", results[0]["reason"])
        self.assertEqual(results[0]["device"], "iphone")


class MiniProgramProbeTest(unittest.TestCase):
    def test_probe_reports_available_boolean_and_reason(self):
        available, reason = MiniprogramAdapter().available()
        self.assertIsInstance(available, bool)
        self.assertTrue(reason)

    def test_cases_are_blocked_with_a_checklist(self):
        results = MiniprogramAdapter().run_cases(
            [{"id": "MP-1", "title": "x", "source_point": "REQ-mp"}]
        )
        self.assertEqual(results[0]["verdict"], "BLOCKED")
        checklist = results[0]["evidence"][0]["checklist"]
        self.assertTrue(checklist)
        self.assertIn("wechatide", " ".join(checklist))


class CapabilityMatrixV05Test(unittest.TestCase):
    def test_every_target_appears(self):
        caps = {c.target: c for c in adapter_base.capabilities()}
        for target in ("api", "web", "h5", "db", "mp-wechat", "perf"):
            self.assertIn(target, caps)

    def test_unavailable_capabilities_explain_themselves(self):
        for cap in adapter_base.capabilities():
            if not cap.available:
                self.assertTrue(cap.reason, f"{cap.target} 不可用但无原因")


if __name__ == "__main__":
    unittest.main()
