"""Compare two runs: what got fixed, what regressed, what is new.

Reports are read by humans, so the diff is grouped by meaning rather than by
field: 修复 / 回归 / 仍失败 / 新增 / 消失 / 状态变化.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .store import meta_dir

GOOD = {"PASS"}
BAD = {"FAIL", "BLOCKED"}


def _key(result: dict) -> str:
    target = result.get("target") or "-"
    return f"{result.get('case_id')}|{target}"


def load_run(root: Path, run_id: str | None = None) -> dict | None:
    runs = meta_dir(root) / "runs"
    if not runs.is_dir():
        return None
    if run_id:
        path = runs / run_id / "summary.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    candidates = sorted(p for p in runs.glob("*/summary.json"))
    if not candidates:
        return None
    return json.loads(candidates[-1].read_text(encoding="utf-8"))


def previous_run(root: Path, run_id: str) -> dict | None:
    runs = meta_dir(root) / "runs"
    candidates = sorted(p.parent.name for p in runs.glob("*/summary.json"))
    if run_id not in candidates:
        return None
    index = candidates.index(run_id)
    if index == 0:
        return None
    path = runs / candidates[index - 1] / "summary.json"
    return json.loads(path.read_text(encoding="utf-8"))


@dataclass
class Change:
    case_id: str
    target: str
    title: str
    before: str
    after: str
    before_reason: str = ""
    after_reason: str = ""

    def as_dict(self) -> dict:
        return {
            "case_id": self.case_id,
            "target": self.target,
            "title": self.title,
            "before": self.before,
            "after": self.after,
            "before_reason": self.before_reason,
            "after_reason": self.after_reason,
        }


@dataclass
class Report:
    base_id: str
    head_id: str
    fixed: list[Change] = field(default_factory=list)
    regressed: list[Change] = field(default_factory=list)
    still_failing: list[Change] = field(default_factory=list)
    changed: list[Change] = field(default_factory=list)
    added: list[Change] = field(default_factory=list)
    removed: list[Change] = field(default_factory=list)
    base_counts: dict = field(default_factory=dict)
    head_counts: dict = field(default_factory=dict)

    @property
    def headline(self) -> str:
        if self.regressed:
            return f"回归 {len(self.regressed)} 条 —— 不建议发布"
        if self.fixed and not self.still_failing:
            return f"修复 {len(self.fixed)} 条，无回归"
        if self.still_failing:
            return f"无回归，仍有 {len(self.still_failing)} 条未通过"
        return "两次运行结论一致"

    def as_dict(self) -> dict:
        return {
            "base": self.base_id,
            "head": self.head_id,
            "headline": self.headline,
            "fixed": [c.as_dict() for c in self.fixed],
            "regressed": [c.as_dict() for c in self.regressed],
            "still_failing": [c.as_dict() for c in self.still_failing],
            "changed": [c.as_dict() for c in self.changed],
            "added": [c.as_dict() for c in self.added],
            "removed": [c.as_dict() for c in self.removed],
            "base_counts": self.base_counts,
            "head_counts": self.head_counts,
        }


def compare(base: dict, head: dict) -> Report:
    report = Report(
        base_id=base.get("run_id", "?"),
        head_id=head.get("run_id", "?"),
        base_counts=base.get("counts") or {},
        head_counts=head.get("counts") or {},
    )
    base_map = {_key(r): r for r in base.get("results") or []}
    head_map = {_key(r): r for r in head.get("results") or []}

    for key, after in head_map.items():
        before = base_map.get(key)
        if before is None:
            report.added.append(_change(after, "—", after.get("verdict", "?"), "", after.get("reason", "")))
            continue

        b = before.get("verdict", "?")
        a = after.get("verdict", "?")
        change = _change(after, b, a, before.get("reason", ""), after.get("reason", ""))

        if b == a:
            if a in BAD:
                report.still_failing.append(change)
        elif b in BAD and a in GOOD:
            report.fixed.append(change)
        elif b in GOOD and a in BAD:
            report.regressed.append(change)
        else:
            report.changed.append(change)

    for key, before in base_map.items():
        if key not in head_map:
            report.removed.append(
                _change(before, before.get("verdict", "?"), "—", before.get("reason", ""), "")
            )

    return report


def _change(result: dict, before: str, after: str, br: str, ar: str) -> Change:
    return Change(
        case_id=result.get("case_id", "?"),
        target=result.get("target") or "—",
        title=result.get("title", ""),
        before=before,
        after=after,
        before_reason=br or "",
        after_reason=ar or "",
    )


def _delta(before: dict, after: dict) -> str:
    states = ["PASS", "FAIL", "BLOCKED", "NOT_RUN", "OBSERVATION", "NON_DEFECT", "KNOWN_GAP"]
    parts = []
    for state in states:
        b = int(before.get(state) or 0)
        a = int(after.get(state) or 0)
        if a != b:
            parts.append(f"{state} {b}→{a}")
    return "，".join(parts) or "无变化"


def render(report: Report) -> str:
    lines = [f"运行对比：`{report.base_id}` → `{report.head_id}`", ""]
    lines.append(f"**结论：{report.headline}**")
    lines.append("")
    lines.append(f"七态变化：{_delta(report.base_counts, report.head_counts)}")
    lines.append("")

    def section(title: str, changes: list[Change]) -> None:
        if not changes:
            return
        lines.append(f"## {title}（{len(changes)}）")
        lines.append("")
        lines.append("| 用例 | 端 | 标题 | 之前 | 现在 | 原因 |")
        lines.append("|---|---|---|---|---|---|")
        for c in changes:
            reason = (c.after_reason or c.before_reason or "").replace("|", "/")[:120]
            lines.append(
                f"| `{c.case_id}` | {c.target} | {c.title} | {c.before} | **{c.after}** | {reason} |"
            )
        lines.append("")

    section("回归（PASS → 非 PASS）", report.regressed)
    section("修复（非 PASS → PASS）", report.fixed)
    section("仍未通过（FAIL / BLOCKED）", report.still_failing)
    section("状态变化", report.changed)
    section("新增用例", report.added)
    section("消失的用例", report.removed)

    if not any([report.regressed, report.fixed, report.still_failing,
                report.changed, report.added, report.removed]):
        lines.append("两次运行结果完全一致。")
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("> 「消失的用例」可能是被删除，也可能是本轮没有执行到——它不等于修好了。")
    return "\n".join(lines)
