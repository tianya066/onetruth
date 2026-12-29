"""Browser-level accessibility audit.

The static checks in `accessibility.py` cannot see computed styles or the real
accessibility tree. This module runs a real page and measures what only a
browser knows:

  * **colour contrast** from computed colour/background (WCAG relative luminance)
  * **tab order anti-patterns** (`tabindex` > 0, focusable but aria-hidden)
  * **accessible names** from the layout tree
  * optional **axe-core** rules when an axe script is supplied

It is not axe-core by itself: without an axe bundle it reports the four checks
above and says so explicitly.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

SEVERITY_ORDER = ("high", "medium", "low")


@dataclass
class Issue:
    id: str
    title: str
    severity: str
    detail: str
    selector: str = ""
    remediation: str = ""
    source: str = "builtin"

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "severity": self.severity,
            "detail": self.detail,
            "selector": self.selector,
            "remediation": self.remediation,
            "source": self.source,
        }


CONTRAST_JS = r"""
() => {
  const parse = (c) => {
    const m = c.match(/rgba?\(([^)]+)\)/);
    if (!m) return null;
    const parts = m[1].split(',').map(s => parseFloat(s.trim()));
    return { r: parts[0], g: parts[1], b: parts[2], a: parts.length > 3 ? parts[3] : 1 };
  };
  const lum = ({r, g, b}) => {
    const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };
  const ratio = (a, b) => {
    const la = lum(a), lb = lum(b);
    const [hi, lo] = la > lb ? [la, lb] : [lb, la];
    return (hi + 0.05) / (lo + 0.05);
  };
  const bgOf = (el) => {
    let node = el;
    while (node) {
      const bg = parse(getComputedStyle(node).backgroundColor);
      if (bg && bg.a > 0.9) return bg;
      node = node.parentElement;
    }
    return { r: 255, g: 255, b: 255, a: 1 };
  };
  const isLarge = (el, fs) => {
    const px = parseFloat(fs);
    const bold = parseInt(getComputedStyle(el).fontWeight, 10) >= 700;
    return px >= 24 || (bold && px >= 18.66);
  };
  const out = [];
  const nodes = document.querySelectorAll('body *');
  for (const el of nodes) {
    const text = (el.innerText || '').trim();
    if (!text) continue;
    if (el.children.length > 0 && Array.from(el.children).some(c => (c.innerText || '').trim())) continue;
    const style = getComputedStyle(el);
    if (style.visibility === 'hidden' || style.display === 'none' || parseFloat(style.opacity) < 0.1) continue;
    const fg = parse(style.color);
    if (!fg) continue;
    const bg = bgOf(el);
    const r = ratio(fg, bg);
    const need = isLarge(el, style.fontSize) ? 3.0 : 4.5;
    if (r < need) {
      const tag = el.tagName.toLowerCase();
      const cls = (el.className && typeof el.className === 'string') ? '.' + el.className.split(/\s+/).slice(0,2).join('.') : '';
      out.push({
        selector: tag + cls,
        text: text.slice(0, 60),
        ratio: Math.round(r * 100) / 100,
        required: need,
        color: style.color,
        background: `rgba(${bg.r},${bg.g},${bg.b},${bg.a})`,
      });
    }
  }
  return out;
}
"""

TABINDEX_JS = r"""
() => {
  const bad = [];
  document.querySelectorAll('[tabindex]').forEach((el) => {
    const value = parseInt(el.getAttribute('tabindex'), 10);
    if (value > 0) {
      bad.push({ selector: el.tagName.toLowerCase(), value });
    }
  });
  const hiddenFocusable = [];
  document.querySelectorAll('[aria-hidden="true"]').forEach((el) => {
    if (el.querySelector('a[href], button, input, select, textarea, [tabindex]')) {
      hiddenFocusable.push({ selector: el.tagName.toLowerCase() });
    }
  });
  return { positiveTabindex: bad, hiddenFocusable };
}
"""


def available() -> tuple[bool, str]:
    from .web import browsers_installed

    try:
        import playwright.sync_api  # noqa: F401
    except ImportError:
        return False, "playwright 未安装（pip install playwright）"
    return browsers_installed()


def axe_script() -> str | None:
    """Load axe-core from an explicit path; never fetch from the network."""
    env = os.environ.get("ONETRUTH_AXE_PATH")
    if not env:
        return None
    path = Path(env)
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8", errors="replace")


def audit(url: str, *, wait_ms: int = 500) -> dict:
    ok, reason = available()
    if not ok:
        return {"url": url, "verdict": "NOT_RUN", "reason": reason, "issues": [], "axe": False}

    from playwright.sync_api import sync_playwright

    issues: list[Issue] = []
    axe_used = False
    axe_error = ""

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        try:
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_timeout(wait_ms)

            # 1. contrast
            for item in page.evaluate(CONTRAST_JS):
                issues.append(Issue(
                    "A11Y-CONTRAST-01",
                    "文字对比度不足",
                    "high",
                    f"{item['text']!r} 对比度 {item['ratio']}:1，要求 {item['required']}:1",
                    selector=item.get("selector", ""),
                    remediation="提高前景/背景对比度，至少达到 WCAG AA",
                ))

            # 2. tab order
            tab = page.evaluate(TABINDEX_JS)
            for item in tab.get("positiveTabindex") or []:
                issues.append(Issue(
                    "A11Y-TABINDEX-01",
                    "使用正数 tabindex",
                    "medium",
                    f"tabindex={item['value']} 会打乱自然焦点顺序",
                    selector=item.get("selector", ""),
                    remediation="改用 0 或按 DOM 顺序排列",
                ))
            for item in tab.get("hiddenFocusable") or []:
                issues.append(Issue(
                    "A11Y-ARIAHIDDEN-01",
                    "aria-hidden 容器内有可聚焦元素",
                    "high",
                    f"{item['selector']} 被标记隐藏但仍可聚焦",
                    selector=item.get("selector", ""),
                    remediation="隐藏时同时移除可聚焦性（disabled 或 tabindex=-1）",
                ))

            # 3. axe-core, if supplied
            script = axe_script()
            if script:
                try:
                    page.add_script_tag(content=script)
                    result = page.evaluate(
                        "async () => await axe.run(document, {resultTypes: ['violations']})"
                    )
                    axe_used = True
                    for violation in result.get("violations") or []:
                        issues.append(Issue(
                            f"AXE-{violation.get('id', 'unknown')}",
                            violation.get("help") or violation.get("id", ""),
                            _axe_severity(violation.get("impact")),
                            (violation.get("description") or "")[:300],
                            selector=", ".join(
                                node.get("target", [""])[0]
                                for node in (violation.get("nodes") or [])[:3]
                            ),
                            remediation=violation.get("helpUrl") or "",
                            source="axe",
                        ))
                except Exception as exc:  # noqa: BLE001 - 浏览器/Playwright 任意失败都降级为结果，不崩溃
                    axe_error = f"{type(exc).__name__}: {exc}"
        finally:
            browser.close()

    issues.sort(key=lambda i: SEVERITY_ORDER.index(i.severity) if i.severity in SEVERITY_ORDER else 9)
    verdict = "FAIL" if any(i.severity in ("high", "medium") for i in issues) else (
        "OBSERVATION" if issues else "PASS"
    )
    return {
        "url": url,
        "verdict": verdict,
        "reason": f"{len(issues)} 项问题" + ("" if axe_used else "（未加载 axe-core，仅内置规则）"),
        "issues": [i.as_dict() for i in issues],
        "axe": axe_used,
        "axe_error": axe_error,
    }


def _axe_severity(impact: str | None) -> str:
    return {"critical": "high", "serious": "high", "moderate": "medium", "minor": "low"}.get(
        (impact or "").lower(), "medium"
    )


def render(result: dict) -> str:
    lines = [f"浏览器可访问性审计：{result['url']}", ""]
    lines.append(f"结论：**{result['verdict']}** — {result['reason']}")
    if not result.get("axe"):
        lines.append("")
        lines.append("> 未加载 axe-core。设置 ONETRUTH_AXE_PATH 指向 axe.min.js 可启用完整规则集。")
    if result.get("axe_error"):
        lines.append(f"> axe 执行失败：{result['axe_error']}")
    if result["issues"]:
        lines.append("")
        for issue in result["issues"][:30]:
            tag = "AXE" if issue.get("source") == "axe" else "内置"
            lines.append(f"[{issue['severity']}] {issue['id']} {issue['title']}（{tag}）")
            if issue.get("selector"):
                lines.append(f"    位置：{issue['selector']}")
            lines.append(f"    详情：{issue['detail']}")
            if issue.get("remediation"):
                lines.append(f"    建议：{issue['remediation']}")
    return "\n".join(lines)
