"""v0.12.1: APP 用例静态校验与 adb 路径配置。"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from onetruth.adapters import appium


def android_case(**over):
    case = {
        "id": "A-1",
        "title": "首页可见",
        "steps": [{"action": "expect_visible", "locate": {"accessibility_id": "home-title"}}],
        "package": "com.example.demo",
        "activity": ".MainActivity",
    }
    case.update(over)
    return case


class ValidateCaseTest(unittest.TestCase):
    def test_valid_android_case_has_no_problem(self):
        self.assertEqual(appium.validate_case(android_case(), "app-android"), [])

    def test_valid_ios_case_has_no_problem(self):
        case = {"id": "I-1", "bundle_id": "com.example.demo",
                "steps": [{"action": "expect_visible", "locate": {"accessibility_id": "home"}}]}
        self.assertEqual(appium.validate_case(case, "app-ios"), [])

    def test_placeholder_package_is_reported_as_placeholder(self):
        problems = appium.validate_case(android_case(package="[APP_PACKAGE]"), "app-android")
        self.assertTrue(any("占位符" in p for p in problems), problems)

    def test_missing_package_and_activity(self):
        case = android_case()
        del case["package"]
        del case["activity"]
        problems = appium.validate_case(case, "app-android")
        self.assertTrue(any("package" in p for p in problems), problems)

    def test_write_without_readback(self):
        case = android_case(
            write=True,
            steps=[
                {"action": "click", "locate": {"accessibility_id": "save"}},
                {"action": "expect_text", "locate": {"accessibility_id": "done"}, "value": "ok"},
            ],
        )
        problems = appium.validate_case(case, "app-android")
        self.assertTrue(any("readback" in p for p in problems), problems)

    def test_write_without_following_assertion(self):
        case = android_case(
            readback="保存后显示完成",
            steps=[{"action": "click", "locate": {"accessibility_id": "save"}}],
        )
        problems = appium.validate_case(case, "app-android")
        self.assertTrue(any("回读断言" in p for p in problems), problems)

    def test_write_with_readback_and_assertion_is_ok(self):
        case = android_case(
            readback="保存后显示完成",
            steps=[
                {"action": "click", "locate": {"accessibility_id": "save"}},
                {"action": "expect_text", "locate": {"accessibility_id": "done"}, "value": "ok"},
            ],
        )
        self.assertEqual(appium.validate_case(case, "app-android"), [])

    def test_coordinate_only_write_is_rejected(self):
        case = android_case(
            readback="x",
            steps=[
                {"action": "click", "locate": {"x": 10, "y": 20}},
                {"action": "expect_visible", "locate": {"accessibility_id": "done"}},
            ],
        )
        problems = appium.validate_case(case, "app-android")
        self.assertTrue(any("坐标" in p for p in problems), problems)

    def test_expect_text_without_value(self):
        case = android_case(steps=[{"action": "expect_text", "locate": {"accessibility_id": "x"}}])
        problems = appium.validate_case(case, "app-android")
        self.assertTrue(any("缺少 value" in p for p in problems), problems)

    def test_unknown_action(self):
        case = android_case(steps=[{"action": "swipe", "locate": {"accessibility_id": "x"}}])
        problems = appium.validate_case(case, "app-android")
        self.assertTrue(any("不支持" in p for p in problems), problems)

    def test_empty_steps(self):
        self.assertTrue(appium.validate_case(android_case(steps=[]), "app-android"))

    def test_app_package_must_exist_when_declared(self):
        case = android_case(app="missing-demo.apk", allow_install=True)
        problems = appium.validate_case(case, "app-android")
        self.assertTrue(any("不存在" in p for p in problems), problems)

    def test_non_app_target_is_rejected(self):
        problems = appium.validate_case(android_case(), "web")
        self.assertTrue(any("不是 APP 端" in p for p in problems), problems)


class AdbPathTest(unittest.TestCase):
    def test_env_override_wins_when_file_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "adb.exe"
            fake.write_bytes(b"stub")
            with patch.dict(os.environ, {"ONETRUTH_ADB_PATH": str(fake)}):
                self.assertEqual(appium.adb_path(), str(fake))

    def test_env_override_falls_back_when_missing(self):
        with patch.dict(os.environ, {"ONETRUTH_ADB_PATH": "C:/definitely/not/here/adb.exe"}):
            with patch.object(appium.shutil, "which", return_value="/usr/bin/adb"):
                self.assertEqual(appium.adb_path(), "/usr/bin/adb")

    def test_no_override_uses_path_lookup(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ONETRUTH_ADB_PATH", None)
            with patch.object(appium.shutil, "which", return_value=None):
                self.assertIsNone(appium.adb_path())


class CapabilityReasonTest(unittest.TestCase):
    def test_capability_matrix_keeps_the_real_blocker(self):
        """配置了 ONETRUTH_ADB_PATH 时，不能把「Appium Server 未启动」改写成「adb 未安装」。"""
        from onetruth.adapters import base as adapter_base

        def fake_capability(platform_name, server_url=appium.DEFAULT_SERVER, udid=None):
            if platform_name == "Android":
                return False, "Appium Server 未启动或不可达：http://127.0.0.1:4723"
            return False, "iOS 模拟器/真机自动化需要 macOS + Xcode + WebDriverAgent"

        with patch.object(appium, "capability", side_effect=fake_capability):
            with patch.object(appium, "adb_path", return_value=r"D:\fake\adb.exe"):
                caps = {c.target: c for c in adapter_base.capabilities()}

        reason = caps["app-android"].reason
        self.assertIn("Appium Server", reason)
        self.assertNotIn("adb 未安装", reason)


if __name__ == "__main__":
    unittest.main()
