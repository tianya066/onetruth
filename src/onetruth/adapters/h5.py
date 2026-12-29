"""H5 adapter: mobile viewport, touch events, mobile user agent.

Reuses the Web adapter's locator chain and step executor. The only difference is
the browser context, because H5 failures are usually viewport/touch problems,
not selector problems.
"""

from __future__ import annotations

from pathlib import Path

from .web import WebAdapter, _file_evidence, _safe_name, _safe_text, browsers_installed

DEVICES = {
    "iphone": {
        "viewport": {"width": 390, "height": 844},
        "device_scale_factor": 3,
        "is_mobile": True,
        "has_touch": True,
        "user_agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
        ),
    },
    "android": {
        "viewport": {"width": 412, "height": 915},
        "device_scale_factor": 2.625,
        "is_mobile": True,
        "has_touch": True,
        "user_agent": (
            "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
        ),
    },
    "tablet": {
        "viewport": {"width": 820, "height": 1180},
        "device_scale_factor": 2,
        "is_mobile": True,
        "has_touch": True,
        "user_agent": (
            "Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
            "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
        ),
    },
}

INSTALL = "pip install playwright && playwright install --with-deps chromium"


class H5Adapter(WebAdapter):
    target = "h5"

    def __init__(self, device: str = "iphone"):
        if device not in DEVICES:
            raise ValueError(f"未知设备 {device}；可选：{', '.join(DEVICES)}")
        self.device = device
        self.profile = DEVICES[device]

    @staticmethod
    def available() -> tuple[bool, str]:
        return browsers_installed()

    def run_cases(self, cases: list[dict], base_url: str,
                  evidence_dir=None, capture_trace: bool = False) -> list[dict]:
        available, reason = self.available()
        if not available:
            return [_not_run(case, reason) for case in cases]

        from playwright.sync_api import sync_playwright

        results: list[dict] = []
        try:
            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch()
                except Exception as exc:  # noqa: BLE001 - 浏览器任意失败都降级为结果，不崩溃
                    return [_not_run(case, f"浏览器启动失败：{exc}") for case in cases]
                try:
                    for case in cases:
                        case_context = browser.new_context(**self.profile)
                        page = case_context.new_page()
                        browser_evidence = {"console_errors": [], "page_errors": [],
                                            "network_failures": []}
                        page.on("console", lambda msg, ev=browser_evidence:
                                ev["console_errors"].append(_safe_text(msg.text))
                                if msg.type == "error" else None)
                        page.on("pageerror", lambda exc, ev=browser_evidence:
                                ev["page_errors"].append(_safe_text(str(exc))))
                        page.on("requestfailed", lambda req, ev=browser_evidence:
                                ev["network_failures"].append({
                                    "url": _safe_text(req.url),
                                    "error": _safe_text(req.failure or "unknown"),
                                }))
                        page.on("response", lambda resp, ev=browser_evidence:
                                ev["network_failures"].append({
                                    "url": _safe_text(resp.url), "status": resp.status,
                                }) if resp.status >= 400 else None)
                        case_trace = None
                        case_dir = None
                        if evidence_dir:
                            case_dir = (Path(evidence_dir) / "h5" /
                                        _safe_name(case.get("id", "case")))
                            case_dir.mkdir(parents=True, exist_ok=True)
                            if capture_trace or case.get("capture_trace"):
                                case_trace = case_dir / "trace.zip"
                                case_context.tracing.start(screenshots=True, snapshots=True, sources=False)
                        try:
                            result = self._run_one(
                                page, case, base_url,
                                evidence_dir=Path(evidence_dir) if evidence_dir else None,
                                browser_evidence={},
                            )
                            if case_dir:
                                shot_path = case_dir / "final.png"
                                try:
                                    page.screenshot(path=str(shot_path), full_page=True)
                                    result["evidence"].append(_file_evidence(shot_path, "screenshot"))
                                except Exception as exc:  # noqa: BLE001 - 浏览器任意失败都降级为结果，不崩溃
                                    browser_evidence["screenshot_error"] = _safe_text(str(exc))
                                    result["evidence"].append({"kind": "screenshot",
                                                               "error": browser_evidence["screenshot_error"]})
                                    if result["verdict"] == "PASS":
                                        result["verdict"] = "BLOCKED"
                                        result["reason"] = "H5 断言结束，但截图证据未能采集"
                            if case_trace:
                                try:
                                    case_context.tracing.stop(path=str(case_trace))
                                    result["evidence"].append(_file_evidence(case_trace, "playwright-trace"))
                                except Exception as exc:  # noqa: BLE001 - 浏览器任意失败都降级为结果，不崩溃
                                    browser_evidence["trace_error"] = _safe_text(str(exc))
                                    result["evidence"].append({"kind": "playwright-trace",
                                                               "error": browser_evidence["trace_error"]})
                                    if result["verdict"] == "PASS":
                                        result["verdict"] = "BLOCKED"
                                        result["reason"] = "H5 断言结束，但所请求的 Trace 未能采集"
                            if any(browser_evidence.values()):
                                result["evidence"].append({"kind": "browser-events", **browser_evidence})
                            result["target"] = "h5"
                            result["device"] = self.device
                            results.append(result)
                        finally:
                            case_context.close()
                finally:
                    browser.close()
        except Exception as exc:  # noqa: BLE001 - 浏览器任意失败都降级为结果，不崩溃
            return [_not_run(case, f"Playwright 初始化失败：{exc}") for case in cases]
        return results


def _not_run(case: dict, reason: str) -> dict:
    return {
        "case_id": case.get("id", "?"),
        "title": case.get("title", ""),
        "target": "h5",
        "source_point": case.get("source_point"),
        "verdict": "NOT_RUN",
        "reason": reason,
        "evidence": [],
    }
