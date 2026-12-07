"""Defect risk prediction from run history.

No model required: the score is derived from what actually happened
(failure rate, flakiness, write operations, recency). A model, if available,
only explains the ranking in words - it never changes the numbers.

This is deliberately explainable: every score carries its factors, because a
prediction nobody can audit is worse than no prediction.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

try:
    from .runner import latest_run
    from .store import meta_dir
except ImportError:  # pragma: no cover
    from onetruth.runner import latest_run
    from onetruth.store import meta_dir

WEIGHTS = {
    "fail_rate": 45,
    "flakiness": 25,
    "write": 12,
    "blocked": 10,
    "recent_fail": 8,
}


@dataclass
class RiskItem:
    case_id: str
    title: str
    score: float
    level: str
    runs: int
    states: dict[str, int] = field(default_factory=dict)
    factors: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "case_id": self.case_id,
            "title": self.title,
            "score": round(self.score, 1),
            "level": self.level,
            "runs": self.runs,
            "states": self.states,
            "factors": self.factors,
        }


def load_history(root: Path) -> list[dict]:
    """Read every run summary under .onetruth/runs, oldest first."""
    runs_dir = meta_dir(root) / "runs"
    if not runs_dir.is_dir():
        return []
    summaries = []
    for path in sorted(runs_dir.glob("*/summary.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if isinstance(data, dict) and data.get("results"):
            summaries.append(data)
    return summaries


def _level(score: float) -> str:
    if score >= 70:
        return "high"
    if score >= 40:
        return "medium"
    if score > 0:
        return "low"
    return "none"


def predict(history: list[dict], cases: list[dict] | None = None) -> list[RiskItem]:
    if not history:
        return []

    case_meta = {c["id"]: c for c in (cases or [])}
    per_case: dict[str, dict] = {}

    for run_index, summary in enumerate(history):
        is_latest = run_index == len(history) - 1
        for result in summary.get("results", []):
            cid = result.get("case_id")
            if not cid:
                continue
            entry = per_case.setdefault(
                cid,
                {
                    "title": result.get("title", ""),
                    "states": {},
                    "runs": 0,
                    "recent_fail": False,
                },
            )
            entry["states"][result["verdict"]] = entry["states"].get(result["verdict"], 0) + 1
            entry["runs"] += 1
            if is_latest and result["verdict"] == "FAIL":
                entry["recent_fail"] = True

    items: list[RiskItem] = []
    for cid, entry in per_case.items():
        runs = entry["runs"]
        states = entry["states"]
        fails = states.get("FAIL", 0)
        blocked = states.get("BLOCKED", 0)
        observations = states.get("OBSERVATION", 0)

        fail_rate = fails / runs if runs else 0.0
        judged = fails + states.get("PASS", 0) + observations
        # Flakiness: the more evenly split between PASS and non-PASS, the worse.
        flakiness = 0.0
        if judged >= 2:
            dominant = max(states.get("PASS", 0), fails + blocked)
            flakiness = 1 - dominant / judged

        meta = case_meta.get(cid, {})
        write = bool(meta.get("write"))

        score = (
            fail_rate * WEIGHTS["fail_rate"]
            + flakiness * WEIGHTS["flakiness"]
            + (WEIGHTS["write"] if write else 0)
            + (blocked / runs) * WEIGHTS["blocked"] if runs else 0
        )
        if entry["recent_fail"]:
            score += WEIGHTS["recent_fail"]

        factors = []
        if fails:
            factors.append(f"{runs} 次运行中失败 {fails} 次")
        if flakiness >= 0.4:
            factors.append(f"结果不稳定（flaky 指数 {flakiness:.2f}）")
        if write:
            factors.append("写操作用例，失败影响面更大")
        if blocked:
            factors.append(f"阻塞 {blocked} 次，说明前置不稳")
        if entry["recent_fail"]:
            factors.append("最近一次运行失败")
        if not factors:
            factors.append("历史稳定")

        items.append(
            RiskItem(
                case_id=cid,
                title=entry["title"],
                score=min(score, 100.0),
                level=_level(min(score, 100.0)),
                runs=runs,
                states=states,
                factors=factors,
            )
        )

    items.sort(key=lambda item: item.score, reverse=True)
    return items


def render(items: list[RiskItem], top: int = 10) -> str:
    if not items:
        return "缺陷预测：没有足够的历史运行数据（至少跑两次再来）。"
    lines = ["缺陷预测（基于历史运行，可解释）", ""]
    lines.append("| 用例 | 风险分 | 等级 | 依据 |")
    lines.append("|---|---:|---|---|")
    for item in items[:top]:
        lines.append(
            f"| `{item.case_id}` | {item.score:.0f} | {item.level} | {'；'.join(item.factors)} |"
        )
    lines.append("")
    high = [i for i in items if i.level == "high"]
    lines.append(
        f"高风险 {len(high)} 条。建议把它们排进下一轮必跑，而不是等它自己暴露。"
    )
    lines.append("")
    lines.append("> 说明：这是统计预测，不是缺陷判定；分数高只代表「值得优先看」。")
    return "\n".join(lines)
