"""Playwright adapter.

Playwright is optional. When it is missing every web case becomes NOT_RUN with
the install command, which keeps the capability matrix honest and the demo
runnable on a machine without browsers.
"""

from __future__ import annotations

import hashlib
import os
import re
import sys
from pathlib import Path

from ..locators import Locator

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
    def run_cases(self, cases: list[dict], base_url: str,
                  evidence_dir: Path | None = None,
                  capture_trace: bool = False) -> list[dict]:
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
                try:
                    for case in cases:
                        context = browser.new_context()
                        page = context.new_page()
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
                                    "url": _safe_text(resp.url),
                                    "status": resp.status,
                                }) if resp.status >= 400 else None)

                        trace_path = None
                        if evidence_dir:
                            case_dir = Path(evidence_dir) / self.target / _safe_name(case.get("id", "case"))
                            case_dir.mkdir(parents=True, exist_ok=True)
                            trace_path = case_dir / "trace.zip"
                            if capture_trace or case.get("capture_trace"):
                                # Keep DOM snapshots and screenshots, but don't embed
                                # source files. Traces can contain typed field values;
                                # they stay in the local, git-ignored run-artifacts.
                                context.tracing.start(screenshots=True, snapshots=True, sources=False)

                        try:
                            # Treat each case as an isolated browser profile; a
                            # failed write or cookie mutation must not leak into
                            # the next case.
                            result = self._run_one(page, case, base_url,
                                                   Path(evidence_dir) if evidence_dir else None,
                                                   browser_evidence)
                            screenshot = None
                            if evidence_dir:
                                screenshot_path = case_dir / "final.png"
                                try:
                                    page.screenshot(path=str(screenshot_path), full_page=True)
                                    screenshot = _file_evidence(screenshot_path, "screenshot")
                                except Exception as exc:  # noqa: BLE001 - 浏览器任意失败都降级为结果，不崩溃
                                    browser_evidence["screenshot_error"] = _safe_text(str(exc))

                            if trace_path and capture_trace:
                                try:
                                    context.tracing.stop(path=str(trace_path))
                                    trace = _file_evidence(trace_path, "playwright-trace")
                                except Exception as exc:  # noqa: BLE001 - 浏览器任意失败都降级为结果，不崩溃
                                    trace = {"kind": "playwright-trace",
                                             "error": _safe_text(str(exc))}
                            else:
                                trace = None

                            if screenshot:
                                result["evidence"].append(screenshot)
                            elif evidence_dir:
                                result["evidence"].append({"kind": "screenshot", "error":
                                                           browser_evidence.get("screenshot_error", "截图未生成")})
                                if result["verdict"] == "PASS":
                                    result["verdict"] = "BLOCKED"
                                    result["reason"] = "UI 断言结束，但截图证据未能采集"
                            if trace:
                                result["evidence"].append(trace)
                                if trace.get("error") and result["verdict"] == "PASS":
                                    result["verdict"] = "BLOCKED"
                                    result["reason"] = "UI 断言结束，但已请求的 Playwright Trace 未能采集"
                            if any(browser_evidence.values()):
                                result["evidence"].append({"kind": "browser-events",
                                                           **browser_evidence})
                            results.append(result)
                        finally:
                            context.close()
                finally:
                    browser.close()
        except Exception as exc:  # noqa: BLE001 - 浏览器任意失败都降级为结果，不崩溃
            return [_not_run(case, f"Playwright 初始化失败：{exc}") for case in cases]
        return results

    def _run_one(self, page, case: dict, base_url: str,
                 evidence_dir: Path | None = None,
                 browser_evidence: dict | None = None) -> dict:
        steps = case.get("steps") or []
        evidence: list[dict] = []
        browser_evidence = browser_evidence if browser_evidence is not None else {}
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
                    or action in ("click", "fill")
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
                if evidence_dir:
                    before = _capture_snapshot(page, evidence_dir, self.target,
                                               case.get("id", "case"), idx, "before")
                    if before:
                        evidence.append(before)
                evidence.append({"step": idx, "action": action, "matched_level": level,
                                 "skipped": skipped})

                if action == "click":
                    element.click()
                elif action == "tap":
                    element.tap()
                elif action == "fill":
                    element.fill(step.get("value", ""))
                elif action == "expect_text":
                    if step.get("value") is None:
                        return _result(case, "BLOCKED", "expect_text 缺少 value 断言", evidence)
                    actual = element.inner_text()
                    if step["value"] not in actual:
                        return _result(case, "FAIL",
                                       f"文本不符：期望含 {step['value']!r}，实际 {actual!r}",
                                       evidence)
                elif action == "expect_visible":
                    if not element.is_visible():
                        return _result(case, "FAIL", "元素不可见", evidence)
                elif action == "expect_value":
                    actual = element.input_value()
                    expected = step.get("value")
                    if expected is not None and str(expected) != str(actual):
                        return _result(case, "FAIL", "输入值断言不符", evidence)
                else:
                    return _result(case, "FAIL", f"未知动作 {action}", evidence)

                if action in ("click", "fill") and evidence_dir:
                    after = _capture_snapshot(page, evidence_dir, self.target,
                                              case.get("id", "case"), idx, "after")
                    if after:
                        evidence.append(after)

            if browser_evidence.get("console_errors"):
                evidence.append({"kind": "console-errors", "items": browser_evidence["console_errors"]})
            if browser_evidence.get("page_errors"):
                evidence.append({"kind": "page-errors", "items": browser_evidence["page_errors"]})
            if browser_evidence.get("network_failures"):
                evidence.append({"kind": "network-failures", "items": browser_evidence["network_failures"]})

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


_SECRET = re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/-]+=*|([?&](?:token|key|secret|password)=)[^&#\s]+")


def _safe_text(value: str) -> str:
    text = str(value)
    text = _SECRET.sub(lambda m: (m.group(1) or m.group(2) or "") + "[REDACTED]", text)
    return text[:2000]


def _safe_name(value: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value))[:80]
    return safe or "case"


def _file_evidence(path: Path, kind: str) -> dict:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"kind": kind, "path": str(path), "bytes": path.stat().st_size,
            "sha256": digest}


def _capture_snapshot(page, evidence_dir: Path, target: str,
                      case_id: str, step: int, phase: str) -> dict | None:
    folder = Path(evidence_dir) / _safe_name(target) / _safe_name(case_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"step-{step:03d}-{phase}.png"
    try:
        page.screenshot(path=str(path), full_page=True)
        return _file_evidence(path, "screenshot")
    except Exception as exc:  # noqa: BLE001 - 浏览器任意失败都降级为结果，不崩溃
        return {"kind": "screenshot", "error": _safe_text(str(exc))}
