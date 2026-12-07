"""H5 adapter: mobile viewport, touch events, mobile user agent.

Reuses the Web adapter's locator chain and step executor. The only difference is
the browser context, because H5 failures are usually viewport/touch problems,
not selector problems.
"""

from __future__ import annotations

from .web import WebAdapter, browsers_installed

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

    def run_cases(self, cases: list[dict], base_url: str) -> list[dict]:
        available, reason = self.available()
        if not available:
            return [_not_run(case, reason) for case in cases]

        from playwright.sync_api import sync_playwright

        results: list[dict] = []
        try:
            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch()
                except Exception as exc:  # noqa: BLE001
                    return [_not_run(case, f"浏览器启动失败：{exc}") for case in cases]
                context = browser.new_context(**self.profile)
                page = context.new_page()
                try:
                    for case in cases:
                        result = self._run_one(page, case, base_url)
                        result["target"] = "h5"
                        result["device"] = self.device
                        results.append(result)
                finally:
                    context.close()
                    browser.close()
        except Exception as exc:  # noqa: BLE001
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
