"""Native app adapter tests. Protocol tests use a local fake Appium endpoint."""

from __future__ import annotations

import base64
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar
from unittest.mock import patch

from onetruth.adapters import appium

PNG = base64.b64encode(b"\x89PNG\r\n\x1a\nfixture-image").decode("ascii")


class FakeAppiumHandler(BaseHTTPRequestHandler):
    requests: ClassVar[list] = []

    def log_message(self, *args):
        pass

    def _send(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.requests.append(("GET", self.path, None))
        if self.path == "/status":
            return self._send(200, {"value": {"ready": True}})
        if self.path.endswith("/screenshot"):
            return self._send(200, {"value": PNG})
        if self.path.endswith("/source"):
            return self._send(200, {"value": "<hierarchy><node text='Home'/></hierarchy>"})
        if self.path.endswith("/text"):
            return self._send(200, {"value": "saved" if self.path.startswith("/session/s-1/element/e-3/") else "Home"})
        if self.path.endswith("/displayed"):
            return self._send(200, {"value": True})
        if self.path.endswith("/attribute/value"):
            return self._send(200, {"value": "saved"})
        return self._send(404, {"value": {"error": "unknown command", "message": self.path}})

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")) or 0)
        payload = json.loads(raw) if raw else {}
        self.requests.append(("POST", self.path, payload))
        if self.path == "/session":
            caps = payload.get("capabilities", {}).get("alwaysMatch", {})
            self.server.last_caps = caps
            return self._send(200, {"sessionId": "s-1", "value": {"capabilities": caps}})
        if self.path.endswith("/element"):
            if payload.get("using") == "accessibility id" and payload.get("value") == "home-title":
                return self._send(200, {"value": {"element-6066-11e4-a52e-4f735466cecf": "e-1"}})
            if payload.get("using") == "accessibility id" and payload.get("value") == "save":
                return self._send(200, {"value": {"element-6066-11e4-a52e-4f735466cecf": "e-2"}})
            if payload.get("using") == "accessibility id" and payload.get("value") == "saved-label":
                return self._send(200, {"value": {"element-6066-11e4-a52e-4f735466cecf": "e-3"}})
            return self._send(404, {"value": {"error": "no such element"}})
        if self.path.endswith("/click") or self.path.endswith("/back"):
            return self._send(200, {"value": None})
        if self.path.endswith("/value"):
            return self._send(200, {"value": None})
        return self._send(404, {"value": {"error": "unknown command"}})

    def do_DELETE(self):
        self.requests.append(("DELETE", self.path, None))
        return self._send(200, {"value": None})


class AppiumAdapterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        FakeAppiumHandler.requests.clear()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeAppiumHandler)
        cls.server.last_caps = {}
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        FakeAppiumHandler.requests.clear()

    def test_server_status_probe(self):
        ok, reason = appium._probe_server(self.url)
        self.assertTrue(ok, reason)

    def test_server_path_with_wd_hub_is_not_duplicated(self):
        adapter = appium.AppiumAdapter("Android", self.url + "/wd/hub")
        adapter._request("/session", "POST", {"x": 1})
        self.assertEqual(FakeAppiumHandler.requests[0][1], "/wd/hub/session")

    def test_android_capabilities_preserve_app_state(self):
        adapter = appium.AppiumAdapter("Android", self.url, udid="emulator-5554",
                                       package="org.example.app", activity=".MainActivity")
        caps = adapter._caps({"steps": []})
        self.assertTrue(caps["appium:noReset"])
        self.assertFalse(caps["appium:fullReset"])
        self.assertEqual(caps["appium:udid"], "emulator-5554")
        self.assertEqual(caps["appium:appPackage"], "org.example.app")
        self.assertEqual(caps["appium:appActivity"], ".MainActivity")

    def test_app_install_requires_explicit_opt_in(self):
        adapter = appium.AppiumAdapter("Android", self.url)
        with self.assertRaisesRegex(ValueError, "allow_install"):
            adapter._caps({"app": "some.apk"})

    def test_install_opt_in_still_requires_existing_package(self):
        adapter = appium.AppiumAdapter("Android", self.url)
        with self.assertRaises(FileNotFoundError):
            adapter._caps({"app": "missing-test-app.apk", "allow_install": True})

    def test_text_assertion_captures_screenshot_and_source_only_when_opted_in(self):
        adapter = appium.AppiumAdapter("Android", self.url, package="org.example.app",
                                       activity=".MainActivity", capture_source=True)
        with tempfile.TemporaryDirectory() as tmp:
            result = adapter._run_one({
                "id": "APP-HOME", "title": "home visible", "source_point": "REQ-APP-1",
                "steps": [{"action": "expect_text", "locate": {"accessibility_id": "home-title"},
                           "value": "Home"}],
            }, Path(tmp))
            self.assertEqual(result["verdict"], "PASS", result["reason"])
            kinds = {entry.get("kind") for entry in result["evidence"]}
            self.assertIn("screenshot", kinds)
            self.assertIn("app-source", kinds)
            screenshot = next(e for e in result["evidence"] if e.get("kind") == "screenshot")
            self.assertTrue(Path(screenshot["path"]).is_file())
            self.assertEqual(len(screenshot["sha256"]), 64)
        self.assertIn(("DELETE", "/session/s-1", None), FakeAppiumHandler.requests)

    def test_missing_assertion_locator_is_fail(self):
        adapter = appium.AppiumAdapter("Android", self.url, package="org.example.app",
                                       activity=".MainActivity")
        result = adapter._run_one({
            "id": "APP-MISSING", "steps": [{"action": "expect_text",
                                                "locate": {"accessibility_id": "missing"},
                                                "value": "x"}],
        }, None)
        self.assertEqual(result["verdict"], "FAIL")

    def test_write_requires_declared_and_executable_readback(self):
        adapter = appium.AppiumAdapter("Android", self.url, package="org.example.app",
                                       activity=".MainActivity")
        result = adapter._run_one({
            "id": "APP-WRITE", "write": True,
            "steps": [{"action": "click", "locate": {"accessibility_id": "save"}}],
        }, None)
        self.assertEqual(result["verdict"], "BLOCKED")
        self.assertIn("readback", result["reason"])

        result = adapter._run_one({
            "id": "APP-WRITE", "write": True, "readback": "保存后的值可见",
            "steps": [
                {"action": "click", "locate": {"accessibility_id": "save"}},
                {"action": "expect_text", "locate": {"accessibility_id": "saved-label"},
                 "value": "saved"},
            ],
        }, None)
        self.assertEqual(result["verdict"], "PASS", result["reason"])

    def test_click_defaults_to_write_and_requires_readback(self):
        """click/tap/fill 默认视为写操作：误点不可逆，所以必须带回读。"""
        adapter = appium.AppiumAdapter("Android", self.url, package="org.example.app",
                                       activity=".MainActivity")
        result = adapter._run_one({
            "id": "APP-OBSERVE", "steps": [
                {"action": "click", "locate": {"accessibility_id": "home-title"}},
                {"action": "expect_text", "locate": {"accessibility_id": "home-title"},
                 "value": "Home"},
            ],
        }, None)
        self.assertEqual(result["verdict"], "BLOCKED")
        self.assertIn("readback", result["reason"])

    def test_coordinate_only_write_is_blocked(self):
        adapter = appium.AppiumAdapter("Android", self.url, package="org.example.app",
                                       activity=".MainActivity")
        result = adapter._run_one({
            "id": "APP-COORD", "write": True, "readback": "saved",
            "steps": [{"action": "click", "locate": {"x": 10, "y": 20}}],
        }, None)
        self.assertEqual(result["verdict"], "BLOCKED")

    def test_empty_locator_does_not_match_coordinate_or_fake_pass(self):
        adapter = appium.AppiumAdapter("Android", self.url, package="org.example.app",
                                       activity=".MainActivity")
        result = adapter._run_one({
            "id": "APP-EMPTY", "steps": [{"action": "expect_visible", "locate": {}}],
        }, None)
        self.assertEqual(result["verdict"], "FAIL")

    def test_webdriver_session_setup_failure_is_blocked(self):
        adapter = appium.AppiumAdapter("Android", self.url, package="org.example.app",
                                       activity=".MainActivity")
        with patch.object(adapter, "_new_session", side_effect=appium.AppiumSetupError("driver missing")):
            result = adapter._run_one({"id": "APP-SETUP", "steps": [{"action": "screenshot"}]}, None)
        self.assertEqual(result["verdict"], "BLOCKED")
        self.assertIn("driver missing", result["reason"])

    def test_no_device_returns_not_run(self):
        adapter = appium.AppiumAdapter("Android", self.url)
        with patch.object(appium.shutil, "which",
                          side_effect=lambda name: "appium.exe" if name == "appium" else None), \
                patch.object(appium, "_installed_drivers", return_value={"uiautomator2"}):
            results = adapter.run_cases([{"id": "APP-NO-DEVICE", "steps": [{"action": "screenshot"}]}])
        self.assertEqual(results[0]["verdict"], "NOT_RUN")
        self.assertIn("adb", results[0]["reason"])

    def test_ios_on_windows_reports_platform_requirement(self):
        with patch.object(appium.shutil, "which", return_value="appium.exe"), \
                patch.object(appium, "_installed_drivers", return_value={"xcuitest"}), \
                patch.object(appium.sys, "platform", "win32"):
            ok, reason = appium.capability("iOS", self.url)
        self.assertFalse(ok)
        self.assertIn("macOS + Xcode", reason)


if __name__ == "__main__":
    unittest.main()
