"""v0.12 tests: UI evidence, report links, Appium platform gates."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from onetruth import report
from onetruth.adapters import appium
from onetruth.store import init_project


class ReportEvidenceLinkTest(unittest.TestCase):
    def test_local_screenshot_link_is_relative_to_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            init_project(root, "evidence")
            evidence = root / ".onetruth" / "runs" / "r1" / "web" / "C1" / "final.png"
            evidence.parent.mkdir(parents=True)
            evidence.write_bytes(b"png")
            summary = {
                "run_id": "r1", "finished_at": "2026-12-07T12:00:00+0800",
                "total": 1, "pass_rate": "100.0%",
                "counts": {"PASS": 1},
                "results": [{"case_id": "C1", "target": "web", "title": "t",
                             "verdict": "PASS", "reason": "ok",
                             "evidence": [{"kind": "screenshot", "path": str(evidence)}]}],
            }
            md = report.write_report(root, summary).read_text(encoding="utf-8")
            self.assertIn("[截图](../runs/r1/web/C1/final.png)", md)

    def test_external_path_is_not_emitted_as_a_link(self):
        summary = {
            "run_id": "r1", "finished_at": "now", "total": 1,
            "counts": {"PASS": 1}, "results": [{
                "case_id": "C1", "target": "web", "title": "t",
                "verdict": "PASS", "reason": "ok",
                "evidence": [{"kind": "screenshot", "path": "C:/private/secret.png"}],
            }],
        }
        rendered = report.render(summary)
        self.assertNotIn("[截图](C:/private", rendered)
        self.assertIn("secret.png", rendered)


class CapabilityGateTest(unittest.TestCase):
    def test_android_device_selection_is_checked(self):
        with patch.object(appium.shutil, "which", return_value="appium.exe"):
            with patch.object(appium, "_probe_server", return_value=(True, "ready")):
                with patch.object(appium, "_installed_drivers", return_value={"uiautomator2"}):
                    with patch.object(appium.shutil, "which", side_effect=lambda name: {
                        "appium": "appium.exe", "adb": "adb.exe"}.get(name)):
                        with patch.object(appium, "_adb_devices", return_value=[
                            {"udid": "emulator-5554", "detail": "model:Pixel"}
                        ]):
                            ok, reason = appium.capability("Android", "http://127.0.0.1:4723", "missing")
        self.assertFalse(ok)
        self.assertIn("missing", reason)

    def test_ios_platform_gate_is_explicit(self):
        with patch.object(appium.shutil, "which", return_value="appium.exe"):
            with patch.object(appium, "_probe_server", return_value=(True, "ready")):
                with patch.object(appium, "_installed_drivers", return_value={"xcuitest"}):
                    with patch.object(appium.sys, "platform", "win32"):
                        ok, reason = appium.capability("iOS", "http://127.0.0.1:4723")
        self.assertFalse(ok)
        self.assertIn("macOS + Xcode", reason)


if __name__ == "__main__":
    unittest.main()
