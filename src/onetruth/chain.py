"""Cross-target chains: run steps on different targets, passing data along.

A chain is a list of steps; each step declares its own target and, optionally,
what to capture from the result. Later steps interpolate `{{var}}`.

Design rules:
  * a chain stops at the first non-PASS step - continuing would produce
    meaningless follow-up failures;
  * captured values are recorded in evidence so the hand-off is auditable;
  * a step whose target has no runner becomes BLOCKED, not skipped.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

VAR = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


class ChainError(ValueError):
    pass


@dataclass
class StepOutcome:
    index: int
    target: str
    title: str
    verdict: str
    reason: str
    captured: dict = field(default_factory=dict)
    evidence: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "index": self.index,
            "target": self.target,
            "title": self.title,
            "verdict": self.verdict,
            "reason": self.reason,
            "captured": self.captured,
            "evidence": self.evidence,
        }


def interpolate(value, variables: dict):
    """Replace {{var}} in strings; recurse into dicts/lists. Unknown vars raise."""
    if isinstance(value, str):
        def repl(match: re.Match) -> str:
            key = match.group(1)
            if key not in variables:
                raise ChainError(f"未定义的变量：{key}")
            return str(variables[key])
        return VAR.sub(repl, value)
    if isinstance(value, dict):
        return {k: interpolate(v, variables) for k, v in value.items()}
    if isinstance(value, list):
        return [interpolate(v, variables) for v in value]
    return value


def extract(payload, path: str):
    """Minimal JSONPath: `$.a.b` / `$.items[0].id`."""
    if not path.startswith("$"):
        raise ChainError(f"capture 路径必须以 $ 开头：{path}")
    current = payload
    for token in re.findall(r"\.([A-Za-z_][A-Za-z0-9_]*)|\[(\d+)\]", path[1:]):
        key, index = token
        if key:
            if not isinstance(current, dict) or key not in current:
                raise ChainError(f"路径 {path} 在字段 {key} 处不存在")
            current = current[key]
        else:
            position = int(index)
            if not isinstance(current, list) or position >= len(current):
                raise ChainError(f"路径 {path} 下标 {position} 越界")
            current = current[position]
    return current


def validate(chain: list[dict], known: set[str] | None = None) -> None:
    if not chain:
        raise ChainError("chain 为空")
    declared: set[str] = set(known or ())
    for index, step in enumerate(chain, start=1):
        if not isinstance(step, dict):
            raise ChainError(f"第 {index} 步不是对象")
        if not step.get("target"):
            raise ChainError(f"第 {index} 步缺少 target")
        text = json.dumps(step, ensure_ascii=False)
        for name in VAR.findall(text):
            if name not in declared:
                raise ChainError(
                    f"第 {index} 步引用了尚未捕获的变量 {name}；"
                    "捕获必须在更早的步骤里用 save 声明"
                )
        for name in (step.get("save") or {}).keys():
            declared.add(name)


def run(chain: list[dict], runner_for, *, context: dict | None = None) -> dict:
    """Execute a chain.

    `runner_for(step, variables)` returns `(verdict, reason, payload, evidence)`.
    """
    validate(chain, set((context or {}).keys()))
    variables: dict = dict(context or {})
    outcomes: list[StepOutcome] = []

    for index, step in enumerate(chain, start=1):
        try:
            resolved = interpolate(step, variables)
        except ChainError as exc:
            outcomes.append(StepOutcome(index, step.get("target", "?"),
                                        step.get("title", ""), "BLOCKED", str(exc)))
            break

        target = resolved.get("target", "?")
        title = resolved.get("title") or target
        verdict, reason, payload, evidence = runner_for(resolved, variables)

        captured: dict = {}
        if verdict == "PASS":
            for name, path in (resolved.get("save") or {}).items():
                try:
                    captured[name] = extract(payload, path)
                except ChainError as exc:
                    verdict, reason = "FAIL", f"捕获失败：{exc}"

        variables.update(captured)
        outcomes.append(
            StepOutcome(index, target, title, verdict, reason, captured, evidence)
        )
        if verdict != "PASS":
            break

    counts: dict[str, int] = {}
    for outcome in outcomes:
        counts[outcome.verdict] = counts.get(outcome.verdict, 0) + 1

    return {
        "steps": [o.as_dict() for o in outcomes],
        "variables": variables,
        "verdict": _overall(outcomes),
        "counts": counts,
        "stopped_early": len(outcomes) < len(chain),
    }


def _overall(outcomes: list[StepOutcome]) -> str:
    if not outcomes:
        return "BLOCKED"
    if any(o.verdict == "FAIL" for o in outcomes):
        return "FAIL"
    if any(o.verdict == "BLOCKED" for o in outcomes):
        return "BLOCKED"
    if all(o.verdict == "PASS" for o in outcomes):
        return "PASS"
    return "NOT_RUN"


def render(result: dict) -> str:
    lines = [f"链路结果：{result['verdict']}", ""]
    lines.append("| 步 | 端 | 动作 | 结果 | 说明 | 捕获 |")
    lines.append("|---:|---|---|---|---|---|")
    for step in result["steps"]:
        captured = ", ".join(f"{k}={v}" for k, v in step["captured"].items()) or "—"
        lines.append(
            f"| {step['index']} | {step['target']} | {step['title']} | "
            f"**{step['verdict']}** | {step['reason']} | {captured} |"
        )
    if result["stopped_early"]:
        lines.append("")
        lines.append("> 链路在首个非 PASS 步骤处停止：后续步骤依赖它的结果。")
    if result["variables"]:
        lines.append("")
        lines.append("变量：" + ", ".join(f"`{k}={v}`" for k, v in result["variables"].items()))
    return "\n".join(lines)
