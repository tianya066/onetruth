"""Native Android / iOS app adapter via the Appium WebDriver protocol.

The adapter talks to an already-running Appium server over stdlib urllib.
It never installs/uninstalls an app unless a case explicitly says
`allow_install: true`; it never resets app data; it never enables a device.

Locator order: accessibility_id -> resource_id/id -> text -> xpath.
Coordinates are intentionally not implemented for writes: a native screen can
move between devices, orientation and keyboard states, and a wrong tap can
submit or delete data.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_SERVER = "http://127.0.0.1:4723"
ANDROID_INSTALL = {
    "windows": "winget install Google.PlatformTools; npm i -g appium; appium driver install uiautomator2",
    "macos": "brew install android-platform-tools; npm i -g appium; appium driver install uiautomator2",
    "linux": "sudo apt install android-tools-adb; npm i -g appium; appium driver install uiautomator2",
}
IOS_INSTALL = "macOS only: xcode-select --install; npm i -g appium; appium driver install xcuitest"


def _configured(value) -> bool:
    if value is None:
        return False
    text = str(value).strip()
    return bool(text) and not (text.startswith("[") and text.endswith("]"))


def adb_path() -> str | None:
    """Locate adb.

    Emulators ship their own adb (MuMu, Nox, LDPlayer) and it is often not on
    PATH. `ONETRUTH_ADB_PATH` lets a project point at that exact binary instead
    of requiring the user to mutate their global PATH.
    """
    override = os.environ.get("ONETRUTH_ADB_PATH")
    if override:
        candidate = Path(override).expanduser()
        if candidate.is_file():
            return str(candidate)
    return shutil.which("adb")


class AppiumSetupError(RuntimeError):
    """Session setup/capability issue; classify as BLOCKED, not app defect."""


APP_ACTIONS = {
    "click", "tap", "fill",
    "expect_text", "expect_visible", "expect_value", "get_text",
    "back", "screenshot",
}
WRITE_ACTIONS = {"click", "tap", "fill"}
ELEMENT_ACTIONS = {
    "click", "tap", "fill", "expect_text", "expect_visible", "expect_value", "get_text",
}


def validate_case(case: dict, target: str) -> list[str]:
    """Static validation for a compiled APP case: no device, no Appium server.

    This is the check that can run during code review or on a developer laptop
    with no emulator attached. It deliberately mirrors the runtime gates, so a
    case that passes here fails only for environment or real app reasons.
    """
    problems: list[str] = []
    steps = case.get("steps") or []
    if not steps:
        problems.append("用例没有 steps")
        return problems

    if target == "app-android":
        has_app = bool(case.get("app")) and bool(case.get("allow_install"))
        session_caps = case.get("session") or {}
        raw_package = case.get("package") or session_caps.get("appium:appPackage")
        raw_activity = case.get("activity") or session_caps.get("appium:appActivity")
        has_package = any(_configured(v) for v in (
            case.get("package"), session_caps.get("appium:appPackage")))
        has_activity = any(_configured(v) for v in (
            case.get("activity"), session_caps.get("appium:appActivity")))
        if has_app and not Path(str(case["app"])).expanduser().exists():
            problems.append(f"app 安装包不存在：{case['app']}")
        if not has_app and not (has_package and has_activity):
            if any(isinstance(v, str) and v.strip().startswith("[") for v in (raw_package, raw_activity)):
                problems.append("package / activity 仍是占位符，需替换为真实值")
            else:
                problems.append("Android 需 package + activity，或 app 安装包 + allow_install: true")
        if case.get("app") and not case.get("allow_install"):
            problems.append("提供了 app 安装包但未声明 allow_install: true")
    elif target == "app-ios":
        has_app = bool(case.get("app")) and bool(case.get("allow_install"))
        session_caps = case.get("session") or {}
        raw_bundle = case.get("bundle_id") or session_caps.get("appium:bundleId")
        has_bundle = any(_configured(v) for v in (
            case.get("bundle_id"), session_caps.get("appium:bundleId")))
        if has_app and not Path(str(case["app"])).expanduser().exists():
            problems.append(f"app 安装包不存在：{case['app']}")
        if not has_app and not has_bundle:
            if isinstance(raw_bundle, str) and raw_bundle.strip().startswith("["):
                problems.append("bundle_id 仍是占位符，需替换为真实值")
            else:
                problems.append("iOS 需 bundle_id，或 app 安装包 + allow_install: true")
    else:
        problems.append(f"不是 APP 端：{target}")

    mutations: list[int] = []
    for index, step in enumerate(steps, start=1):
        action = step.get("action")
        if action not in APP_ACTIONS:
            problems.append(f"第 {index} 步动作不支持：{action}")
            continue
        if action in ("expect_text", "expect_value") and "value" not in step:
            problems.append(f"第 {index} 步 {action} 缺少 value")
        if action in ELEMENT_ACTIONS:
            locator = step.get("locate") or {}
            has_semantic = any(locator.get(k) for k in
                               ("accessibility_id", "resource_id", "text", "xpath"))
            has_coordinate = (locator.get("coordinate") is not None
                              or (locator.get("x") is not None and locator.get("y") is not None))
            if not has_semantic and not has_coordinate:
                problems.append(f"第 {index} 步缺少定位器")
            elif not has_semantic and (step.get("write") or action in WRITE_ACTIONS):
                problems.append(f"第 {index} 步写操作只有坐标，APP 禁止坐标定位")
        if step.get("write") or action in WRITE_ACTIONS:
            mutations.append(index)

    if mutations:
        if not case.get("readback"):
            problems.append("写操作缺少 readback 声明")
        last = mutations[-1]
        if not any(s.get("action") in ("expect_text", "expect_visible", "expect_value")
                   for s in steps[last:]):
            problems.append("最后一次写操作之后没有回读断言")
    return problems


def _platform_key() -> str:
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def _port_open(url: str, timeout: float = 0.5) -> bool:
    parsed = urllib.parse.urlparse(url)
    host, port = parsed.hostname or "127.0.0.1", parsed.port or 4723
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _http_json(url: str, timeout: float = 5.0, method: str = "GET", payload=None) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            parsed = json.loads(raw) if raw else {}
            # W3C WebDriver may put errors inside a 200 envelope's `value`.
            if isinstance(parsed, dict) and isinstance(parsed.get("value"), dict):
                if parsed["value"].get("error"):
                    return {"error": parsed["value"]}
                if parsed.get("sessionId") and not parsed["value"].get("sessionId"):
                    parsed["value"]["sessionId"] = parsed["sessionId"]
            return parsed if isinstance(parsed, dict) else {"value": parsed}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {"message": raw[:300]}
        return {"error": payload}
    except (OSError, urllib.error.URLError) as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


def _server_prefix(server_url: str) -> str:
    # server_url is the configured root endpoint (possibly already including
    # /wd/hub); never append the legacy prefix twice.
    return ""


def _probe_server(server_url: str) -> tuple[bool, str]:
    if not _port_open(server_url):
        return False, f"Appium Server 未启动或不可达：{server_url}；运行 `appium --address 127.0.0.1 --port 4723`"
    url = server_url.rstrip("/") + "/status"
    data = _http_json(url, timeout=2)
    if data.get("error"):
        return False, f"端口开放，但不是可用的 Appium WebDriver 服务：{data['error']}"
    value = data.get("value") or {}
    if value.get("ready") is False:
        return False, f"Appium Server 正在启动或未就绪：{value.get('message', '')}"
    if not value and data.get("status") != 0:
        return False, "Appium /status 响应结构未知；请确认服务器是 Appium 2+ 并检查 /status"
    return True, "Appium WebDriver /status ready"


def _adb_devices() -> list[dict]:
    adb = adb_path()
    if not adb:
        return []
    try:
        completed = subprocess.run([adb, "devices", "-l"], check=False, capture_output=True,
                                   text=True, timeout=8, encoding="utf-8", errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return []
    devices = []
    for line in completed.stdout.splitlines()[1:]:
        fields = line.split()
        if len(fields) >= 2 and fields[1] == "device":
            devices.append({"udid": fields[0], "detail": " ".join(fields[2:])})
    return devices


def _installed_drivers(appium_path: str) -> set[str] | None:
    try:
        completed = subprocess.run(
            [appium_path, "driver", "list", "--installed", "--json"],
            check=False,
            capture_output=True, text=True, timeout=10, encoding="utf-8", errors="replace",
        )
        payload = json.loads(completed.stdout or "{}")
        installed = payload.get("installed") or {}
        if isinstance(installed, dict):
            return {str(name).lower() for name in installed}
        if isinstance(installed, list):
            return {str(item.get("name", item)).lower() if isinstance(item, dict)
                    else str(item).lower() for item in installed}
        return set()
    except Exception:  # noqa: BLE001 - 外部工具/设备任意失败都降级为 NOT_RUN/BLOCKED 结果
        return None


def _ios_devices() -> list[str]:
    xcrun = shutil.which("xcrun")
    if not xcrun:
        return []
    try:
        completed = subprocess.run(
            [xcrun, "simctl", "list", "devices", "available", "--json"],
            check=False,
            capture_output=True, text=True, timeout=15, encoding="utf-8", errors="replace",
        )
        data = json.loads(completed.stdout or "{}")
        return [d.get("udid", "") for group in (data.get("devices") or {}).values()
                for d in group if d.get("isAvailable")]
    except Exception:  # noqa: BLE001 - 外部工具/设备任意失败都降级为 NOT_RUN/BLOCKED 结果
        return []


def capability(platform_name: str, server_url: str = DEFAULT_SERVER,
               udid: str | None = None) -> tuple[bool, str]:
    name = platform_name.lower()
    appium = shutil.which("appium")
    if not appium:
        hint = IOS_INSTALL if name in ("ios", "iphone", "ipad") else ANDROID_INSTALL.get(_platform_key(), "npm i -g appium")
        return False, "Appium 未安装；" + hint

    server_ok, server_reason = _probe_server(server_url)
    if not server_ok:
        return False, server_reason

    drivers = _installed_drivers(appium)
    if name == "android":
        if not adb_path():
            return False, ("未找到 adb：安装 " + ANDROID_INSTALL.get(_platform_key(), ANDROID_INSTALL["linux"])
                           + "；或用 ONETRUTH_ADB_PATH 指向模拟器自带的 adb.exe")
        devices = _adb_devices()
        if not devices:
            return False, "没有已授权的 Android 设备/模拟器；`adb devices -l` 应显示 device 状态"
        if udid and not any(d["udid"] == udid for d in devices):
            return False, f"指定的 Android 设备 {udid} 未处于 device 状态；请检查 `adb devices -l`"
        if drivers is None:
            return False, "无法读取 Appium driver 列表；运行 `appium driver list --installed --json` 检查"
        if not any("uiautomator2" in item for item in drivers):
            return False, "缺 UiAutomator2 driver；执行 `appium driver install uiautomator2`"
        return True, f"Appium + UiAutomator2 就绪，设备 {len(devices)} 台"

    if name in ("ios", "iphone", "ipad"):
        if sys.platform != "darwin":
            return False, "iOS 模拟器/真机自动化需要 macOS + Xcode + WebDriverAgent"
        if not shutil.which("xcrun"):
            return False, "未找到 xcrun；" + IOS_INSTALL
        if drivers is None:
            return False, "无法读取 Appium driver 列表；运行 `appium driver list --installed --json` 检查"
        if not any("xcuitest" in item for item in drivers):
            return False, "缺 XCUITest driver；执行 `appium driver install xcuitest`"
        devices = _ios_devices()
        if not devices:
            return False, "未发现可用 iOS Simulator；打开 Xcode → Settings → Platforms 安装模拟器"
        if udid and udid not in devices:
            return False, f"指定的 iOS Simulator {udid} 不可用；请检查 `xcrun simctl list devices available`"
        return True, f"Appium + XCUITest 就绪，模拟器 {len(devices)} 台"

    return False, f"不支持的平台：{platform_name}（当前支持 Android / iOS）"


class AppiumAdapter:
    target = "app-android"

    def __init__(self, platform_name: str = "Android", server_url: str = DEFAULT_SERVER,
                 udid: str | None = None, timeout: float = 30.0,
                 package: str | None = None, activity: str | None = None,
                 bundle_id: str | None = None, capture_source: bool = False,
                 capture_logcat: bool = False):
        self.platform_name = platform_name
        self.target = "app-ios" if platform_name.lower() in ("ios", "iphone", "ipad") else "app-android"
        self.server_url = server_url.rstrip("/")
        self.prefix = _server_prefix(self.server_url)
        self.udid = udid
        self.timeout = timeout
        self.package = package
        self.activity = activity
        self.bundle_id = bundle_id
        self.capture_source = capture_source
        self.capture_logcat = capture_logcat

    def available(self) -> tuple[bool, str]:
        return capability(self.platform_name, self.server_url, self.udid)

    def _request(self, path: str, method: str = "GET", payload=None) -> dict:
        response = _http_json(self.server_url + path, self.timeout, method, payload)
        if response.get("error") is not None:
            return response
        if isinstance(response, dict) and "value" in response:
            value = response["value"]
            if isinstance(value, dict) and response.get("sessionId") and not value.get("sessionId"):
                value["sessionId"] = response["sessionId"]
            return {"value": value}
        return {"value": response}

    def run_cases(self, cases: list[dict], evidence_dir: Path | None = None) -> list[dict]:
        ok, reason = self.available()
        if not ok:
            return [self._not_run(case, reason) for case in cases]
        if evidence_dir is None:
            return [self._result(case, "BLOCKED",
                                 "APP 执行需要 evidence_dir，以便保留截图取证", [])
                    for case in cases]
        return [self._run_one(case, evidence_dir) for case in cases]

    def _caps(self, case: dict) -> dict:
        session = dict(case.get("session") or {})
        automation = "UiAutomator2" if self.target == "app-android" else "XCUITest"
        caps = {
            "platformName": "Android" if self.target == "app-android" else "iOS",
            "appium:automationName": automation,
            "appium:noReset": True,
            "appium:fullReset": False,
            "appium:newCommandTimeout": 120,
        }
        if self.udid:
            caps["appium:udid"] = self.udid
        if self.target == "app-android":
            package = case.get("package") if _configured(case.get("package")) else None
            activity = case.get("activity") if _configured(case.get("activity")) else None
            package = package or self.package
            activity = activity or self.activity
            if package:
                caps["appium:appPackage"] = package
            if activity:
                caps["appium:appActivity"] = activity
        elif _configured(case.get("bundle_id") or self.bundle_id):
            bundle_id = case.get("bundle_id") if _configured(case.get("bundle_id")) else None
            caps["appium:bundleId"] = bundle_id or self.bundle_id
        # Never allow a case to silently weaken data-preservation defaults.
        for key in ("appium:noReset", "appium:fullReset"):
            if key in session and session[key] != caps[key]:
                raise ValueError(f"session 不得覆盖 {key} 默认值 {caps[key]}")
        caps.update(session)

        app = case.get("app")
        if app:
            if not case.get("allow_install"):
                raise ValueError("用例提供 app 安装包但未声明 allow_install: true")
            app_path = Path(app).expanduser().resolve()
            if not app_path.exists() or not (app_path.is_file() or app_path.is_dir()):
                raise FileNotFoundError(f"安装包不存在：{app_path}")
            caps["appium:app"] = str(app_path)
        return caps

    def _new_session(self, case: dict) -> str:
        caps = self._caps(case)
        response = self._request("/session", "POST", {
            "capabilities": {"alwaysMatch": caps, "firstMatch": [{}]}
        })
        if response.get("error"):
            raise AppiumSetupError(f"创建 Appium session 失败：{response['error']}")
        value = response.get("value") or {}
        session_id = value.get("sessionId") or response.get("sessionId")
        if not session_id:
            raise AppiumSetupError(f"Appium 响应缺少 sessionId：{value}")
        return str(session_id)

    def _element(self, session_id: str, locator: dict) -> tuple[str, str, list[str]]:
        strategies: list[tuple[str, str, str]] = []
        if locator.get("accessibility_id"):
            strategies.append(("accessibility id", "accessibility_id", str(locator["accessibility_id"])))
        if locator.get("resource_id"):
            strategies.append(("id", "resource_id", str(locator["resource_id"])))
        if locator.get("text"):
            text = str(locator["text"]).replace('"', '\\"')
            if self.target == "app-android":
                strategies.append(("-android uiautomator", "text", f'new UiSelector().text("{text}")'))
            else:
                strategies.append(("-ios predicate string", "text", f'label == "{text}"'))
        if locator.get("xpath"):
            strategies.append(("xpath", "xpath", str(locator["xpath"])))

        skipped: list[str] = []
        for using, label, value in strategies:
            found = self._request(f"/session/{session_id}/element", "POST",
                                  {"using": using, "value": value})
            if found.get("error"):
                skipped.append(label)
                continue
            payload = found.get("value") or {}
            element = payload.get("element-6066-11e4-a52e-4f735466cecf") if isinstance(payload, dict) else None
            element = element or (payload.get("ELEMENT") if isinstance(payload, dict) else None)
            if element:
                return str(element), label, skipped
            skipped.append(label)
        raise LookupError("元素未命中：accessibility_id → resource_id/id → text → xpath")

    def _screenshot(self, session_id: str, case_id: str, index: str,
                    evidence_dir: Path | None, overwrite: bool = False) -> dict | None:
        if evidence_dir is None:
            return None
        response = self._request(f"/session/{session_id}/screenshot")
        encoded = response.get("value")
        if response.get("error") or not isinstance(encoded, str):
            return {"kind": "screenshot", "error": response.get("error", "无截图数据")}
        try:
            blob = base64.b64decode(encoded, validate=True)
        except Exception as exc:  # noqa: BLE001 - 外部工具/设备任意失败都降级为 NOT_RUN/BLOCKED 结果
            return {"kind": "screenshot", "error": f"截图 base64 解析失败：{exc}"}
        suffix = ".png" if blob.startswith(b"\x89PNG\r\n\x1a\n") else ".jpg" if blob.startswith(b"\xff\xd8\xff") else ".bin"
        folder = Path(evidence_dir) / self.target / _safe_name(case_id)
        folder.mkdir(parents=True, exist_ok=True)
        stem = _safe_name(index)
        target = folder / f"{stem}{suffix}"
        if target.exists() and not overwrite:
            n = 2
            while (folder / f"{stem}-{n}{suffix}").exists():
                n += 1
            target = folder / f"{stem}-{n}{suffix}"
        target.write_bytes(blob)
        return {"kind": "screenshot", "path": str(target), "bytes": len(blob),
                "sha256": hashlib.sha256(blob).hexdigest(), "format": suffix[1:]}

    def _capture_page_source(self, session_id: str, case_id: str,
                             evidence_dir: Path | None) -> dict | None:
        if evidence_dir is None:
            return None
        response = self._request(f"/session/{session_id}/source")
        if response.get("error"):
            return {"kind": "app-source", "error": response["error"]}
        source = response.get("value")
        if not isinstance(source, str):
            return {"kind": "app-source", "error": "Appium source 不是字符串"}
        blob = source.encode("utf-8")
        folder = Path(evidence_dir) / self.target / _safe_name(case_id)
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / "page-source.xml"
        target.write_bytes(blob)
        return {"kind": "app-source", "path": str(target), "bytes": len(blob),
                "sha256": hashlib.sha256(blob).hexdigest()}

    def _capture_logcat(self, case: dict, evidence_dir: Path | None) -> dict | None:
        if evidence_dir is None or self.target != "app-android":
            return None
        adb = adb_path()
        if not adb:
            return {"kind": "logcat", "error": "adb 未找到"}
        command = [adb]
        if self.udid:
            command += ["-s", self.udid]
        command += ["logcat", "-d", "-t", "500"]
        try:
            completed = subprocess.run(command, check=False, capture_output=True, text=True, timeout=15,
                                       encoding="utf-8", errors="replace")
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {"kind": "logcat", "error": f"{type(exc).__name__}: {exc}"}
        if completed.returncode:
            return {"kind": "logcat", "error": (completed.stderr or "adb logcat failed")[:500]}
        # Retain only likely diagnostic severities, bounded to 100 lines.
        lines = [line for line in completed.stdout.splitlines()
                 if re.search(r"\s[EWAF]/|\b(?:FATAL EXCEPTION|AndroidRuntime)\b", line)]
        text = "\n".join(lines[-100:])
        text = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._~+/-]+=*", r"\1[REDACTED]", text)
        text = re.sub(r"(?i)((?:token|secret|password|passwd|api[_-]?key)\s*[:=]\s*)\S+",
                      r"\1[REDACTED]", text)
        blob = text.encode("utf-8")
        folder = Path(evidence_dir) / self.target / _safe_name(case.get("id", "case"))
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "logcat-errors.txt"
        path.write_bytes(blob)
        return {"kind": "logcat", "path": str(path), "bytes": len(blob),
                "lines": len(lines[-100:]), "sha256": hashlib.sha256(blob).hexdigest()}

    def _run_one(self, case: dict, evidence_dir: Path | None) -> dict:
        session_id = None
        evidence: list[dict] = []
        final_verdict = "BLOCKED"
        final_reason = "未开始执行"
        try:
            steps = case.get("steps") or []
            # click/tap/fill 默认视为写操作：误点不可逆，所以必须带回读。
            # 与下方逐步的 write 判定保持一致，不能只在 case.write=true 时才检查。
            mutation_indices = [
                i for i, step in enumerate(steps)
                if step.get("write")
                or step.get("action") in ("click", "tap", "fill")
            ]
            if mutation_indices:
                if not case.get("readback"):
                    return self._result(case, "BLOCKED", "APP 写操作缺少 readback 声明", evidence)
                last_mutation = mutation_indices[-1]
                if not any(
                    step.get("action") in ("expect_text", "expect_visible", "expect_value")
                    for step in steps[last_mutation + 1:]
                ):
                    return self._result(
                        case, "BLOCKED",
                        "APP 写操作需要在写入之后提供 expect_text / expect_visible / expect_value 回读断言",
                        evidence,
                    )

            if self.target == "app-android":
                has_app = bool(case.get("app")) and bool(case.get("allow_install"))
                session_caps = case.get("session") or {}
                has_package = any(_configured(value) for value in (
                    case.get("package"), self.package, session_caps.get("appium:appPackage")))
                has_activity = any(_configured(value) for value in (
                    case.get("activity"), self.activity, session_caps.get("appium:appActivity")))
                if not has_app and not (has_package and has_activity):
                    return self._result(
                        case, "BLOCKED",
                        "Android 用例需声明已安装应用的 package + activity，或提供 app 包并显式 allow_install: true",
                        evidence,
                    )
            elif not (any(_configured(value) for value in (
                      case.get("bundle_id"), self.bundle_id,
                      (case.get("session") or {}).get("appium:bundleId"))) or
                      (case.get("app") and case.get("allow_install"))):
                return self._result(
                    case, "BLOCKED",
                    "iOS 用例需声明已安装应用的 bundle_id，或提供 app 包并显式 allow_install: true",
                    evidence,
                )

            session_id = self._new_session(case)
            if not steps:
                final_verdict, final_reason = "BLOCKED", "APP 用例没有 steps"
                return self._result(case, final_verdict, final_reason, evidence)

            for index, step in enumerate(steps, start=1):
                action = step.get("action")
                if action in ("expect_text", "expect_value") and "value" not in step:
                    final_verdict, final_reason = "BLOCKED", f"第 {index} 步 {action} 缺少 value 断言"
                    return self._result(case, final_verdict, final_reason, evidence)
                if action == "screenshot":
                    shot = self._screenshot(session_id, case.get("id", "case"),
                                            f"step-{index:03d}", evidence_dir)
                    if shot:
                        evidence.append(shot)
                    if shot and shot.get("error"):
                        final_verdict, final_reason = "BLOCKED", f"第 {index} 步截图证据缺失：{shot['error']}"
                        return self._result(case, final_verdict, final_reason, evidence)
                    continue
                if action == "back":
                    outcome = self._request(f"/session/{session_id}/back", "POST", {})
                    evidence.append({"step": index, "action": action, "result": outcome})
                    if outcome.get("error"):
                        final_verdict, final_reason = "FAIL", f"第 {index} 步：{outcome['error']}"
                        return self._result(case, final_verdict, final_reason, evidence)
                    continue
                if action not in ("click", "tap", "fill", "expect_text", "get_text",
                                  "expect_visible", "expect_value"):
                    final_verdict, final_reason = "BLOCKED", f"不支持的 APP 动作：{action}"
                    return self._result(case, final_verdict, final_reason, evidence)

                locator = step.get("locate") or {}
                write = bool(case.get("write") or step.get("write") or
                              action in ("click", "tap", "fill"))
                coordinate_only = (locator.get("coordinate") or
                                   (locator.get("x") is not None and locator.get("y") is not None))
                if write and coordinate_only and not any(
                    locator.get(k) for k in ("accessibility_id", "resource_id", "text", "xpath")
                ):
                    final_verdict, final_reason = "BLOCKED", "APP 写操作禁止仅用坐标定位"
                    return self._result(case, final_verdict, final_reason, evidence)

                try:
                    element_id, matched, skipped = self._element(session_id, locator)
                except LookupError as exc:
                    # Coordinate-only reads are not a fake hit-test: Appium adapter
                    # currently requires a semantic locator for all assertions too.
                    final_verdict = "BLOCKED" if locator.get("coordinate") else "FAIL"
                    final_reason = f"第 {index} 步：{exc}"
                    return self._result(case, final_verdict, final_reason, evidence)

                entry = {"step": index, "action": action, "element_id": element_id,
                         "matched_level": matched, "skipped": skipped}
                if action in ("click", "tap"):
                    outcome = self._request(f"/session/{session_id}/element/{element_id}/click", "POST", {})
                elif action == "fill":
                    outcome = self._request(f"/session/{session_id}/element/{element_id}/value",
                                            "POST", {"text": str(step.get("value", ""))})
                elif action in ("expect_text", "get_text"):
                    outcome = self._request(f"/session/{session_id}/element/{element_id}/text")
                    actual = outcome.get("value")
                    if action == "expect_text":
                        expected = step.get("value")
                        # Do not echo actual UI text; it may contain PII.
                        entry["actual_length"] = len(str(actual or ""))
                        entry["actual_sha256"] = hashlib.sha256(str(actual or "").encode()).hexdigest()
                        if expected is not None and str(expected) not in str(actual):
                            evidence.append(entry | {"result": "text_mismatch"})
                            final_verdict, final_reason = "FAIL", f"第 {index} 步文本断言不符（expected 值不回显）"
                            return self._result(case, final_verdict, final_reason, evidence)
                    else:
                        # Explicit extraction is allowed, but callers must opt in
                        # with capture_value to avoid accidentally retaining PII.
                        if step.get("capture_value"):
                            entry["captured"] = actual
                        else:
                            entry["actual_length"] = len(str(actual or ""))
                elif action == "expect_value":
                    outcome = self._request(
                        f"/session/{session_id}/element/{element_id}/attribute/value"
                    )
                    actual = outcome.get("value")
                    expected = step.get("value")
                    entry["actual_length"] = len(str(actual or ""))
                    entry["actual_sha256"] = hashlib.sha256(str(actual or "").encode()).hexdigest()
                    if expected is not None and str(actual) != str(expected):
                        evidence.append(entry | {"result": "value_mismatch"})
                        final_verdict, final_reason = "FAIL", f"第 {index} 步输入值断言不符（实际值不回显）"
                        return self._result(case, final_verdict, final_reason, evidence)
                elif action == "expect_visible":
                    outcome = self._request(f"/session/{session_id}/element/{element_id}/displayed")
                    if outcome.get("value") is not True:
                        evidence.append(entry | {"result": outcome})
                        final_verdict, final_reason = "FAIL", f"第 {index} 步元素不可见"
                        return self._result(case, final_verdict, final_reason, evidence)

                entry["result"] = outcome
                evidence.append(entry)
                if outcome.get("error"):
                    final_verdict, final_reason = "FAIL", f"第 {index} 步失败：{outcome['error']}"
                    return self._result(case, final_verdict, final_reason, evidence)

                # Capture after every state-changing interaction, not just at the end.
                if action in ("click", "tap", "fill"):
                    shot = self._screenshot(session_id, case.get("id", "case"),
                                            f"step-{index:03d}-after", evidence_dir)
                    if shot:
                        evidence.append(shot)
                    if shot and shot.get("error"):
                        final_verdict, final_reason = "BLOCKED", f"第 {index} 步后截图证据缺失：{shot['error']}"
                        return self._result(case, final_verdict, final_reason, evidence)

            if self.capture_source or case.get("capture_source"):
                page_source = self._capture_page_source(session_id, case.get("id", "case"), evidence_dir)
                if page_source:
                    evidence.append(page_source)
            screenshot = self._screenshot(session_id, case.get("id", "case"), "final", evidence_dir)
            if screenshot:
                evidence.append(screenshot)
            if (self.capture_source or case.get("capture_source")) and page_source and page_source.get("error"):
                final_verdict, final_reason = "BLOCKED", f"页面层级取证缺失：{page_source['error']}"
                return self._result(case, final_verdict, final_reason, evidence)
            if screenshot and screenshot.get("error"):
                final_verdict, final_reason = "BLOCKED", f"最终截图证据缺失：{screenshot['error']}"
                return self._result(case, final_verdict, final_reason, evidence)
            final_verdict, final_reason = "PASS", "APP 步骤与可观察断言全部通过"
            return self._result(case, final_verdict, final_reason, evidence)
        except AppiumSetupError as exc:
            final_verdict, final_reason = "BLOCKED", str(exc)
            return self._result(case, final_verdict, final_reason, evidence)
        except FileNotFoundError as exc:
            final_verdict, final_reason = "BLOCKED", str(exc)
            return self._result(case, final_verdict, final_reason, evidence)
        except (ValueError, LookupError) as exc:
            final_verdict, final_reason = "BLOCKED", str(exc)
            return self._result(case, final_verdict, final_reason, evidence)
        except Exception as exc:  # noqa: BLE001 - 外部工具/设备任意失败都降级为 NOT_RUN/BLOCKED 结果
            final_verdict, final_reason = "FAIL", f"{type(exc).__name__}: {exc}"
            return self._result(case, final_verdict, final_reason, evidence)
        finally:
            if session_id:
                # Failure evidence is captured before session teardown.
                if evidence_dir and final_verdict != "PASS":
                    shot = self._screenshot(session_id, case.get("id", "case"),
                                            "failure-final", evidence_dir)
                    if shot:
                        evidence.append(shot)
                    if (self.capture_source or case.get("capture_source")) and evidence_dir:
                        source = self._capture_page_source(session_id, case.get("id", "case"), evidence_dir)
                        if source:
                            evidence.append(source)
                    if self.capture_logcat or case.get("capture_logcat"):
                        logcat = self._capture_logcat(case, evidence_dir)
                        if logcat:
                            evidence.append(logcat)
                self._request(f"/session/{session_id}", "DELETE")

    def _result(self, case: dict, verdict: str, reason: str, evidence: list) -> dict:
        return {
            "case_id": case.get("id", "?"),
            "title": case.get("title", ""),
            "target": self.target,
            "source_point": case.get("source_point"),
            "verdict": verdict,
            "reason": reason,
            "evidence": evidence,
        }

    def _not_run(self, case: dict, reason: str) -> dict:
        return self._result(case, "NOT_RUN", reason, [])


def _safe_name(value: str) -> str:
    import re

    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value))[:80]
    return safe or "case"
