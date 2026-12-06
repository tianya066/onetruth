"""Security layer tests: the gate matters more than the checks."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from onetruth.security import checks, demo_server, scanner
from onetruth.security.scope import Scope, ScopeError, load_scope, require


class ScopeGateTest(unittest.TestCase):
    def test_missing_scope_file_is_refused(self):
        with self.assertRaises(ScopeError):
            load_scope(None)

    def test_unauthorized_scope_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scope.json"
            path.write_text(json.dumps({
                "authorized": False,
                "targets": ["http://127.0.0.1:8080"],
            }), encoding="utf-8")
            with self.assertRaises(ScopeError):
                load_scope(path)

    def test_empty_targets_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scope.json"
            path.write_text(json.dumps({"authorized": True, "targets": []}), encoding="utf-8")
            with self.assertRaises(ScopeError):
                load_scope(path)

    def test_expired_scope_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scope.json"
            path.write_text(json.dumps({
                "authorized": True,
                "targets": ["http://127.0.0.1:8080"],
                "expires": "2020-01-01",
            }), encoding="utf-8")
            with self.assertRaises(ScopeError):
                load_scope(path)

    def test_target_outside_scope_is_refused(self):
        scope = Scope(authorized=True, targets=["http://127.0.0.1:8080"])
        with self.assertRaises(ScopeError):
            require(scope, "http://example.com")

    def test_prod_environment_refuses_non_local(self):
        scope = Scope(authorized=True, targets=["http://example.com"], environment="prod")
        with self.assertRaises(ScopeError):
            require(scope, "http://example.com")

    def test_wildcard_subdomain_is_allowed(self):
        scope = Scope(authorized=True, targets=["*.example.com"])
        self.assertTrue(scope.covers("http://api.example.com/x"))


class ChecksTest(unittest.TestCase):
    def test_insecure_demo_triggers_findings(self):
        with demo_server.InsecureDjangoServer() as server:
            findings = checks.run_checks(server.base_url)
        ids = {f.id.split(":")[0] for f in findings}
        self.assertIn("SEC-HEADERS-01", ids)
        self.assertIn("SEC-CORS-01", ids)
        self.assertIn("SEC-AUTH-01", ids)
        self.assertIn("SEC-AUTH-02", ids)
        self.assertIn("SEC-COOKIE-01", ids)
        self.assertIn("SEC-ERR-01", ids)
        self.assertIn("SEC-XSS-01", ids)
        self.assertIn("SEC-SQLI-01", ids)

    def test_critical_finding_is_present(self):
        with demo_server.InsecureDjangoServer() as server:
            findings = checks.run_checks(server.base_url)
        critical = [f for f in findings if f.severity == "critical" and f.state == "FAIL"]
        self.assertTrue(critical, "示例服务应至少有一条 critical")

    def test_every_finding_has_evidence_or_reason(self):
        with demo_server.InsecureDjangoServer() as server:
            findings = checks.run_checks(server.base_url)
        for f in findings:
            self.assertTrue(f.detail, f"{f.id} 没有 detail")

    def test_clean_target_yields_no_critical(self):
        from onetruth.demo_server import DemoServer

        with DemoServer() as server:
            findings = checks.run_checks(server.base_url)
        critical = [f for f in findings if f.severity == "critical" and f.state == "FAIL"]
        self.assertEqual(critical, [])


class ScannerTest(unittest.TestCase):
    def test_scan_writes_report_and_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / ".onetruth").mkdir()
            (root / ".onetruth" / "project.json").write_text("{}", encoding="utf-8")
            with demo_server.InsecureDjangoServer() as server:
                summary = scanner.scan(server.base_url, scanner.demo_scope(server.base_url), root)
            self.assertGreater(summary["total"], 0)
            self.assertEqual(sum(summary["state_counts"].values()), summary["total"])
            md = scanner.write_report(root, summary)
            self.assertTrue(md.is_file())
            text = md.read_text(encoding="utf-8")
            self.assertIn("本次不覆盖", text)

    def test_out_of_scope_scan_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / ".onetruth").mkdir()
            scope = Scope(authorized=True, targets=["http://127.0.0.1:1"])
            with self.assertRaises(ScopeError):
                scanner.scan("http://10.255.255.1:1", scope, root)


if __name__ == "__main__":
    unittest.main()
