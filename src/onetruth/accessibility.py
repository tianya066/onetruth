"""Static accessibility checks over a parsed DOM.

These are the failures that are cheap to detect and expensive to ignore:
images without alt, controls without an accessible name, inputs without a label,
a missing lang attribute, skipped heading levels, and empty links/buttons.

They are NOT a replacement for axe-core in a real browser; that runs in v0.6.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field

SEVERITIES = ("high", "medium", "low")


@dataclass
class Issue:
    id: str
    title: str
    severity: str
    detail: str
    remediation: str
    refs: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "severity": self.severity,
            "detail": self.detail,
            "remediation": self.remediation,
            "refs": self.refs,
        }


def check(dom) -> list[Issue]:
    issues: list[Issue] = []

    # 1. document language
    html_nodes = [n for n in dom.nodes if n.tag == "html"]
    if html_nodes and not html_nodes[0].attrs.get("lang"):
        issues.append(Issue(
            "A11Y-LANG-01",
            "<html> 缺少 lang 属性",
            "medium",
            "屏幕阅读器无法确定朗读语言",
            '设置 <html lang="zh-CN">',
            ["WCAG 3.1.1"],
        ))

    # 2. images need alt
    bare_images = [
        n for n in dom.nodes
        if n.tag == "img" and "alt" not in n.attrs
    ]
    if bare_images:
        issues.append(Issue(
            "A11Y-IMG-01",
            f"{len(bare_images)} 张图片缺少 alt",
            "high",
            "图片无替代文本，读屏用户获取不到信息",
            '补充 alt；纯装饰图用 alt=""',
            ["WCAG 1.1.1"],
        ))

    # 3. form controls need an accessible name
    unlabeled = []
    for node in dom.nodes:
        if node.tag not in ("input", "select", "textarea"):
            continue
        if (node.attrs.get("type") or "").lower() in ("hidden", "submit", "button"):
            continue
        if node.attrs.get("aria-label") or node.attrs.get("aria-labelledby"):
            continue
        if node.attrs.get("id"):
            labelled = any(
                n.tag == "label" and n.attrs.get("for") == node.attrs["id"]
                for n in dom.nodes
            )
            if labelled:
                continue
        if node.attrs.get("placeholder") or node.attrs.get("title"):
            continue
        unlabeled.append(node)
    if unlabeled:
        issues.append(Issue(
            "A11Y-LABEL-01",
            f"{len(unlabeled)} 个表单控件缺少可访问名称",
            "high",
            "控件无法被读屏正确识别，也无法被 role+name 定位",
            "使用 <label for> 或 aria-label",
            ["WCAG 3.3.2", "WCAG 4.1.2"],
        ))

    # 4. buttons and links need text
    empty_controls = [
        n for n in dom.nodes
        if n.tag in ("button", "a")
        and not n.text.strip()
        and not (n.attrs.get("aria-label") or n.attrs.get("title"))
        and not (n.tag == "a" and n.attrs.get("href", "").startswith("#") and n.text.strip())
    ]
    if empty_controls:
        issues.append(Issue(
            "A11Y-NAME-01",
            f"{len(empty_controls)} 个按钮/链接没有可见文本",
            "high",
            "图标按钮若无可访问名称，读屏只会念「按钮」",
            "补充文本或 aria-label",
            ["WCAG 4.1.2"],
        ))

    # 5. heading order
    levels = []
    for node in dom.nodes:
        if node.tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            levels.append(int(node.tag[1]))
    for prev, cur in itertools.pairwise(levels):
        if cur > prev + 1:
            issues.append(Issue(
                "A11Y-HEAD-01",
                f"标题层级跳跃：h{prev} → h{cur}",
                "low",
                "层级跳跃会让读屏用户的导航结构错乱",
                "按层级递进使用标题，不要为字号跳级",
                ["WCAG 1.3.1"],
            ))
            break

    # 6. clickable divs (a classic: styled div pretending to be a button)
    fake_buttons = [
        n for n in dom.nodes
        if n.tag == "div" and "btn" in (n.attrs.get("class") or "").split()
        and not n.attrs.get("role")
    ]
    if fake_buttons:
        issues.append(Issue(
            "A11Y-ROLE-01",
            f"{len(fake_buttons)} 个 div 模拟按钮但缺少 role",
            "medium",
            "键盘不可聚焦、读屏不识别、role 定位也匹配不到",
            '改用 <button>，或补 role="button" + tabindex + 键盘事件',
            ["WCAG 4.1.2", "WCAG 2.1.1"],
        ))

    return issues


def render(issues: list[Issue]) -> str:
    if not issues:
        return "可访问性静态检查：未发现问题（范围有限，见文档）"
    lines = [f"可访问性静态检查：{len(issues)} 项", ""]
    for issue in issues:
        lines.append(f"[{issue.severity}] {issue.id} {issue.title}")
        lines.append(f"    详情：{issue.detail}")
        lines.append(f"    修复：{issue.remediation}")
        lines.append(f"    参考：{', '.join(issue.refs)}")
    return "\n".join(lines)
