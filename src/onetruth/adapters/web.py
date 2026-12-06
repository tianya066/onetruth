"""Playwright adapter.

Playwright is optional. When it is missing every web case becomes NOT_RUN with
the install command, which keeps the capability matrix honest and the demo
runnable on a machine without browsers.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from ..locators import Locator, resolve

INSTALL = "pip install playwright && playwright install --with-deps chromium"


def _browser_dirs() -> list[Path]:
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return [base / "ms-playwright"]
    if sys.platform == "darwin":
        return [Path.home() / "Library" / "Caches" / "ms-playwright"]
    return [Path.home() / ".cache" / "ms-playwright"]


def browsers_installed() -> tuple[bool, str]:
    """An installed package is not an installed browser: check the disk."""
    for base in _browser_dirs():
        if not base.is_dir():
            continue
        for entry in base.iterdir():
            if entry.name.startswith("chromium") and entry.is_dir():
                return True, f"已下载：{entry.name}"
    return False, "Playwright 包已安装，但浏览器未下载（playwright install chromium）"


class WebAdapter:
    target = "web"

    @staticmethod
    def available() -> tuple[bool, str]:
        try:
            import playwright.sync_api  # noqa: F401
        except ImportError:
            return False, f"playwright 未安装（{INSTALL}）"
        return browsers_installed()

    # ------------------------------------------------------------------ selectors
    @staticmethod
    def _selector(level: str, locator: Locator) -> str | None:
        """Translate one locator level into a Playwright selector."""
        if level == "testid":
            return f'[data-testid="{locator.testid}"]'
        if level == "role":
            if locator.name:
                return f'role={locator.role}[name="{locator.name}"]'
            return f"role={locator.role}"
        if level == "text":
            return f"text={locator.text}"
        if level == "css":
            return locator.css
        if level == "visual":
            # Offline DOM uses alt/aria-label; the browser can match them as CSS too.
            hint = locator.visual
            return f'[alt*="{hint}"], [aria-label*="{hint}"], [title*="{hint}"]'
        return None  # coordinate needs hit-testing, which we refuse to fake

    # ---------------------------------------------------------------------- run
    def run_cases(self, cases: list[dict], base_url: str) -> list[dict]:
        available, reason = self.available()
        if not available:
            return [_not_run(case, reason) for case in cases]

        from playwright.sync_api import sync_playwright  # imported lazily on purpose

        results: list[dict] = []
        try:
            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch()
                except Exception as exc:  # noqa: BLE001 - launch failure is NOT_RUN, not a crash
                    return [_not_run(case, f"浏览器启动失败：{exc}") for case in cases]
                page = browser.new_page()
                try:
                    for case in cases:
                        results.append(self._run_one(page, case, base_url))
                finally:
                    browser.close()
        except Exception as exc:  # noqa: BLE001
            return [_not_run(case, f"Playwright 初始化失败：{exc}") for case in cases]
        return results

    def _run_one(self, page, case: dict, base_url: str) -> dict:
        steps = case.get("steps") or []
        evidence: list[dict] = []
        try:
            # A case that never navigates would assert against about:blank and fail
            # for the wrong reason. Navigate to the case target first.
            if not any(s.get("action") == "goto" for s in steps):
                page.goto(base_url, wait_until="domcontentloaded")
                evidence.append({"step": 0, "action": "goto", "url": base_url, "implicit": True})

            for idx, step in enumerate(steps, start=1):
                action = step.get("action", "expect")
                if action == "goto":
                    url = step.get("url") or base_url
                    page.goto(url, wait_until="domcontentloaded")
                    evidence.append({"step": idx, "action": "goto", "url": url})
                    continue

                locate_spec = dict(step.get("locate") or {})
                # Keep a write flag declared on the locator itself: it is what stops
                # a write from degrading to coordinates.
                locate_spec["write"] = bool(
                    locate_spec.get("write") or step.get("write") or case.get("write")
                )
                locator = Locator.from_dict(locate_spec)
                chain = locator.levels()
                if locator.is_write_blocked():
                    return _result(
                        case, "BLOCKED",
                        "写操作仅有坐标可用，按规则拒绝降级", evidence,
                    )
                if not chain:
                    return _result(case, "BLOCKED", "定位器为空", evidence)

                matched = None
                skipped: list[str] = []
                for level in chain:
                    selector = self._selector(level, locator)
                    if selector is None:
                        skipped.append(level)
                        continue
                    candidate = page.locator(selector)
                    if candidate.count() > 0:
                        matched = (level, candidate.first)
                        break
                    skipped.append(level)

                if matched is None:
                    if locator.is_write_blocked():
                        return _result(
                            case, "BLOCKED",
                            "写操作仅有坐标可用，按规则拒绝降级", evidence,
                        )
                    return _result(case, "FAIL", "所有定位级别未命中：" + " → ".join(chain), evidence)

                level, element = matched
                evidence.append({"step": idx, "action": action, "matched_level": level,
                                 "skipped": skipped})

                if action == "click":
                    element.click()
                elif action == "fill":
                    element.fill(step.get("value", ""))
                elif action == "expect_text":
                    actual = element.inner_text()
                    if step.get("value") and step["value"] not in actual:
                        return _result(case, "FAIL",
                                       f"文本不符：期望含 {step['value']!r}，实际 {actual!r}",
                                       evidence)
                elif action == "expect_visible":
                    if element.count() == 0:
                        return _result(case, "FAIL", "元素不可见", evidence)
                else:
                    return _result(case, "FAIL", f"未知动作 {action}", evidence)

            return _result(case, "PASS", "步骤全部执行且断言通过", evidence)
        except Exception as exc:  # noqa: BLE001 - browser errors are results, not crashes
            return _result(case, "FAIL", f"{type(exc).__name__}: {exc}", evidence)


def _result(case: dict, verdict: str, reason: str, evidence: list) -> dict:
    return {
        "case_id": case.get("id", "?"),
        "title": case.get("title", ""),
        "target": "web",
        "source_point": case.get("source_point"),
        "verdict": verdict,
        "reason": reason,
        "evidence": evidence,
    }


def _not_run(case: dict, reason: str) -> dict:
    return {
        "case_id": case.get("id", "?"),
        "title": case.get("title", ""),
        "target": "web",
        "source_point": case.get("source_point"),
        "verdict": "NOT_RUN",
        "reason": reason,
        "evidence": [],
    }
