"""Regression scope recommendation.

The goal is not "run everything" (slow, ignored) nor "run nothing" (unsafe), but
"run what this change can plausibly break, plus the smoke set".

Three signals, in order of confidence:
  1. **direct** - a changed file name appears in the case's source/anchor/title
  2. **historical** - the case has failed before and touches a changed area
  3. **risk** - the case scores high on the defect predictor

Anything not selected is reported as NOT selected with a reason, so the report
never implies full coverage.
"""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field
from pathlib import Path

from .insight.predict import load_history, predict
from .store import read_json

STOP_TOKENS = {"src", "lib", "app", "test", "tests", "index", "main", "utils", "common", "__init__"}


@dataclass
class Selection:
    case_id: str
    title: str
    reasons: list[str] = field(default_factory=list)
    risk_score: float = 0.0

    def as_dict(self) -> dict:
        return {
            "case_id": self.case_id,
            "title": self.title,
            "reasons": self.reasons,
            "risk_score": round(self.risk_score, 1),
        }


@dataclass
class Plan:
    changed: list[str]
    selected: list[Selection] = field(default_factory=list)
    skipped: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "changed": self.changed,
            "selected": [s.as_dict() for s in self.selected],
            "skipped": self.skipped,
            "coverage_note": (
                f"选中 {len(self.selected)} 条，未选 {len(self.skipped)} 条。"
                "未选不等于不需要测，只是本轮变更的直接影响面之外。"
            ),
        }


def tokens_from_path(path: str) -> set[str]:
    parts = re.split(r"[\\/]+", path.strip())
    tokens: set[str] = set()
    for part in parts:
        stem = re.sub(r"\.[A-Za-z0-9]+$", "", part)
        if not stem or stem.lower() in STOP_TOKENS:
            continue
        for piece in re.split(r"[_\-.]+", stem):
            if len(piece) >= 3 and piece.lower() not in STOP_TOKENS:
                tokens.add(piece.lower())
    return tokens


def _case_text(case: dict) -> str:
    anchor = case.get("anchor") or {}
    parts = [
        case.get("id", ""),
        case.get("title", ""),
        str(case.get("source_point") or ""),
        str(anchor.get("section") or ""),
        " ".join(case.get("tags") or []),
    ]
    return " ".join(parts).lower()


def recommend(cases: list[dict], changed: list[str], history: list[dict] | None = None,
              top_risk: int = 5) -> Plan:
    plan = Plan(changed=list(changed))
    changed_tokens: dict[str, set[str]] = {p: tokens_from_path(p) for p in changed}
    all_tokens = set().union(*changed_tokens.values()) if changed_tokens else set()

    risk_items = predict(history or [], cases)
    risk_by_id = {item.case_id: item for item in risk_items}
    # Only genuinely high scores qualify. Using `score > 0` here would pull in
    # every write case (they all carry a small base score) and turn the
    # recommendation back into "run everything".
    high_risk_ids = {item.case_id for item in risk_items[:top_risk] if item.score >= 40}

    for case in cases:
        cid = case.get("id", "?")
        reasons: list[str] = []
        text = _case_text(case)

        # 1. direct match
        matched_paths = [
            path for path, tokens in changed_tokens.items()
            if any(token in text for token in tokens)
        ]
        if matched_paths:
            reasons.append("直接相关：" + ", ".join(Path(p).name for p in matched_paths[:3]))

        # 2. always-run smoke (P0)
        if (case.get("priority") == "P0") and not reasons:
            reasons.append("冒烟必跑（P0）")

        # 3. historical failure in a touched area
        risk = risk_by_id.get(cid)
        if risk and risk.score >= 40 and all_tokens:
            reasons.append(f"历史高风险（{risk.score:.0f}）")

        # 4. top-risk regardless of mapping (bounded, so it cannot become "run all")
        if not reasons and cid in high_risk_ids:
            reasons.append(f"预测高风险 Top{top_risk}（{risk.score:.0f}）" if risk else "预测高风险")

        if reasons:
            plan.selected.append(
                Selection(cid, case.get("title", ""), reasons,
                          risk.score if risk else 0.0)
            )
        else:
            plan.skipped.append({
                "case_id": cid,
                "reason": "与本次变更无直接关联，且不在冒烟集内",
            })

    plan.selected.sort(key=lambda s: (-len(s.reasons), -s.risk_score))
    return plan


def load_cases(root: Path) -> list[dict]:
    data = read_json(root / ".onetruth" / "cases" / "cases.json", {"cases": []})
    return data.get("cases", [])


def render(plan: Plan) -> str:
    lines = ["智能回归范围推荐", ""]
    lines.append("变更文件：")
    for path in plan.changed:
        lines.append(f"  - {path}")
    lines.append("")
    if plan.selected:
        lines.append(f"建议执行 {len(plan.selected)} 条：")
        lines.append("")
        lines.append("| 用例 | 依据 | 风险分 |")
        lines.append("|---|---|---:|")
        for item in plan.selected:
            lines.append(
                f"| `{item.case_id}` | {'；'.join(item.reasons)} | {item.risk_score:.0f} |"
            )
    else:
        lines.append("没有匹配到用例——请确认变更路径与用例的 source/anchor 是否对得上。")
    lines.append("")
    lines.append(f"未选 {len(plan.skipped)} 条。")
    lines.append("")
    lines.append("> 未选不等于不需要测，只是不在本轮变更的直接影响面内。")
    lines.append("> 变更路径与用例无映射时，本命令会少选；这时应补 anchor，而不是盲目全量。")
    return "\n".join(lines)
