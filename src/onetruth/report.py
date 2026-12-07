"""Render reports from the run ledger, never from prose.

Every number in the report is recomputed from summary.json so a hand-written
"all green" can never drift away from reality.
"""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import quote

from . import STATE_ZH
from .store import meta_dir, write_json

ORDER = ("PASS", "FAIL", "BLOCKED", "NOT_RUN", "OBSERVATION", "NON_DEFECT", "KNOWN_GAP")


def _evidence_links(evidence: list[dict], report_dir: Path | None,
                    root: Path | None) -> str:
    links = []
    for item in evidence:
        path = item.get("path")
        if not path:
            continue
        label = {
            "screenshot": "截图",
            "playwright-trace": "Playwright Trace",
            "app-source": "APP 页面层级",
            "logcat": "Android logcat",
        }.get(item.get("kind"), item.get("kind", "证据"))
        target = Path(path)
        if report_dir and root:
            try:
                resolved = target.resolve()
                resolved.relative_to(root.resolve())
                rel = os.path.relpath(resolved, report_dir.resolve()).replace(os.sep, "/")
                links.append(f"[{label}]({quote(rel, safe='/-_.')})")
                continue
            except (OSError, ValueError):
                pass
        links.append(f"`{str(path).replace('|', '/')}`")
    return " · ".join(links) if links else (f"{len(evidence)} 份" if evidence else "—")


def render(summary: dict, project: str = "ONE TRUTH", root: Path | None = None) -> str:
    counts = summary.get("counts") or {}
    total = summary.get("total", 0)
    lines: list[str] = []

    lines.append(f"# {project} · 测试报告")
    lines.append("")
    lines.append(f"- 运行号：`{summary.get('run_id')}`")
    lines.append(f"- 完成时间：{summary.get('finished_at')}")
    if summary.get("base_url"):
        lines.append(f"- 被测地址：`{summary.get('base_url')}`")
    lines.append(f"- 用例总数：**{total}**")
    lines.append(f"- 业务通过率：**{summary.get('pass_rate', 'N/A')}**（分母 = PASS + FAIL + OBSERVATION）")
    lines.append("")

    lines.append("## 一、七态计数")
    lines.append("")
    lines.append("| 状态 | 含义 | 数量 |")
    lines.append("|---|---|---:|")
    for state in ORDER:
        lines.append(f"| {state} | {STATE_ZH.get(state, '')} | {counts.get(state, 0)} |")
    lines.append("")
    lines.append(
        "> BLOCKED / NOT_RUN / KNOWN_GAP 不计入通过率分母，也不冒充通过。"
    )
    lines.append("")

    lines.append("## 二、逐条结果")
    lines.append("")
    multi_target = any(r.get("target") for r in summary.get("results", []))
    if multi_target:
        lines.append("| 用例 | 端 | 标题 | 状态 | 原因 | 证据 |")
        lines.append("|---|---|---|---|---|---|")
    else:
        lines.append("| 用例 | 标题 | 状态 | 原因 | 证据 |")
        lines.append("|---|---|---|---|---|")
    for r in summary.get("results", []):
        evidence = r.get("evidence") or []
        ev_cell = _evidence_links(evidence, meta_dir(root) / "reports" if root else None, root)
        reason = (r.get("reason") or "").replace("|", "/")
        if multi_target:
            lines.append(
                f"| `{r['case_id']}` | {r.get('target', '—')} | {r.get('title', '')} | "
                f"**{r['verdict']}** | {reason} | {ev_cell} |"
            )
        else:
            lines.append(
                f"| `{r['case_id']}` | {r.get('title', '')} | **{r['verdict']}** | {reason} | {ev_cell} |"
            )
    lines.append("")

    failures = [r for r in summary.get("results", []) if r["verdict"] == "FAIL"]
    if failures:
        lines.append("## 三、失败明细")
        lines.append("")
        for r in failures:
            lines.append(f"### {r['case_id']} · {r.get('title', '')}")
            lines.append("")
            lines.append(f"- 原因：{r.get('reason')}")
            lines.append(f"- 期望来源：`{r.get('source_point') or '未标注'}`")
            for ev in r.get("evidence") or []:
                if ev.get("path"):
                    links = _evidence_links([ev], meta_dir(root) / "reports" if root else None, root)
                    lines.append(f"- 证据：{links}")
                    if ev.get("kind") == "screenshot" and root:
                        rel = _evidence_links([ev], meta_dir(root) / "reports" if root else None, root)
                        if rel.startswith("["):
                            lines.append(f"  {rel.replace('[截图]', '![截图]')}")
                elif ev.get("metrics"):
                    sample = ", ".join(f"{k}={v:g}" for k, v in list(ev["metrics"].items())[:6])
                    lines.append(f"- 指标：{sample}")
                elif ev.get("tool"):
                    lines.append(f"- 工具：`{ev['tool']}`（{ev.get('state', 'ok')}）")
                elif ev.get("detail"):
                    lines.append(f"- 详情：{ev['detail']}")
            lines.append("")

    blocked = [r for r in summary.get("results", []) if r["verdict"] == "BLOCKED"]
    if blocked:
        lines.append("## 四、阻塞项")
        lines.append("")
        for r in blocked:
            lines.append(f"- `{r['case_id']}`：{r.get('reason')}")
        lines.append("")

    lines.append("## 五、本轮没测什么")
    lines.append("")
    skipped = [r for r in summary.get("results", []) if r["verdict"] == "NOT_RUN"]
    if skipped:
        for r in skipped:
            lines.append(f"- `{r['case_id']}`：{r.get('reason')}")
    else:
        lines.append("- 无显式跳过的用例。")
    lines.append("- 未覆盖的端与类型以适配器能力为准，缺工具时记 NOT_RUN 而不是省略。")
    lines.append("")

    return "\n".join(lines)


def write_report(root: Path, summary: dict, project: str = "ONE TRUTH") -> Path:
    text = render(summary, project, root)
    out_dir = meta_dir(root) / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    md = out_dir / f"report-{summary['run_id']}.md"
    md.write_text(text, encoding="utf-8")
    write_json(out_dir / f"report-{summary['run_id']}.json", summary)
    return md
