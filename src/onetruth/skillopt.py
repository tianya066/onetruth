"""A SkillOpt-style optimizer for prompts and skills.

Inspired by microsoft/SkillOpt (text-space optimizer: trajectory-driven edits,
validation-gated updates, deployable `best_skill.md`). The rule we keep from it
is the important one: **an edit is only accepted if the validation score
strictly improves**. No "looks better to me" edits.

What is local and deterministic:
  * rubric cases check the prompt text itself (must contain / must not contain);
  * the score, the ledger and the accept/reject decision.

What needs a model:
  * behavior cases (send an input, check the output);
  * proposing a candidate rewrite.

Without a model the command still evaluates and reports, but never edits.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

PROMPT_DIR = Path(__file__).resolve().parent / "prompts"
# Evals ship with the package: a prompt-optimizer that cannot find its own
# grading set in an installed wheel is useless.
EVAL_DIR = Path(__file__).resolve().parent / "evals"
REPO_EVAL_DIR = Path(__file__).resolve().parents[2] / "evals"
ARTIFACT_DIR = Path(".onetruth") / "skillopt"


@dataclass
class CaseResult:
    case_id: str
    kind: str
    passed: bool
    detail: str
    skipped: bool = False

    def as_dict(self) -> dict:
        return {
            "case_id": self.case_id,
            "kind": self.kind,
            "passed": self.passed,
            "skipped": self.skipped,
            "detail": self.detail,
        }


@dataclass
class Score:
    passed: int = 0
    total: int = 0
    skipped: int = 0
    results: list[CaseResult] = field(default_factory=list)

    @property
    def ratio(self) -> float:
        return self.passed / self.total if self.total else 0.0

    def as_dict(self) -> dict:
        return {
            "passed": self.passed,
            "total": self.total,
            "skipped": self.skipped,
            "ratio": round(self.ratio, 4),
            "results": [r.as_dict() for r in self.results],
        }


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def evaluate_text(text: str, cases: list[dict]) -> Score:
    score = Score()
    body = _normalize(text)
    for case in cases:
        cid = case.get("id", "?")
        kind = case.get("kind", "rubric")

        if kind == "behavior":
            # Cannot run without a model; skip rather than fake a pass.
            score.skipped += 1
            score.results.append(
                CaseResult(cid, kind, False, "需要模型，未执行（不计入分母）", skipped=True)
            )
            continue

        must = case.get("must_include") or []
        must_not = case.get("must_not_include") or []
        missing = [m for m in must if m not in body]
        present = [m for m in must_not if m in body]

        score.total += 1
        if missing or present:
            detail_parts = []
            if missing:
                detail_parts.append("缺少：" + "、".join(missing))
            if present:
                detail_parts.append("不应出现：" + "、".join(present))
            score.results.append(CaseResult(cid, kind, False, "；".join(detail_parts)))
        else:
            score.passed += 1
            score.results.append(CaseResult(cid, kind, True, "rubric 通过"))
    return score


def load_cases(name: str) -> list[dict]:
    path = EVAL_DIR / name / "golden.jsonl"
    if not path.is_file():
        path = REPO_EVAL_DIR / name / "golden.jsonl"
    if not path.is_file():
        return []
    cases = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            cases.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return cases


def prompt_text(name: str) -> str | None:
    for candidate in (PROMPT_DIR / name / "v1.md", PROMPT_DIR / f"{name}.md"):
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8")
    return None


def propose_candidate(current: str, failures: list[CaseResult], llm) -> str | None:
    """Ask the model for a minimal edit that fixes the failing rubric items."""
    if not llm or not llm.available():
        return None
    problems = "\n".join(f"- {f.case_id}: {f.detail}" for f in failures) or "- 无"
    prompt = (
        "你在优化一段测试 agent 的提示词。只做最小必要修改，保留原有结构与语义。\n"
        "必须修复以下校验失败项：\n"
        f"{problems}\n\n"
        "要求：\n"
        "1) 不得删除任何已有的硬规则；\n"
        "2) 不得引入具体公司、行业或真实业务数据；\n"
        "3) 输出完整的新提示词正文，不要解释，不要 Markdown 代码块包裹。\n\n"
        "当前提示词：\n---\n"
        f"{current}\n---"
    )
    out = llm.chat_json(
        "你是一个严格按校验项修改文本的编辑器。输出 JSON。",
        prompt + '\n\n以 JSON 返回：{"candidate": "<完整新正文>"}',
    )
    if not out or not isinstance(out.get("candidate"), str):
        return None
    candidate = out["candidate"].strip()
    # 20 characters is the floor: shorter than that cannot contain a real rule set,
    # and CJK prompts are dense enough that a larger cutoff would reject valid ones.
    if len(candidate.strip()) < 20:
        return None
    return candidate


def optimize(name: str, llm=None, apply: bool = False) -> dict:
    current = prompt_text(name)
    cases = load_cases(name)
    if current is None:
        return {"ok": False, "reason": f"找不到提示词 {name}"}
    if not cases:
        return {"ok": False, "reason": f"找不到评测集 evals/{name}/golden.jsonl"}

    before = evaluate_text(current, cases)
    report = {
        "skill": name,
        "before": before.as_dict(),
        "accepted": False,
        "reason": "",
        "after": None,
        "artifact": None,
    }

    failures = [r for r in before.results if not r.passed and not r.skipped]
    if not failures:
        report["reason"] = "当前已全部通过，无需优化"
        return report

    candidate = propose_candidate(current, failures, llm)
    if candidate is None:
        if not llm or not llm.available():
            report["reason"] = "未启用模型或模型未返回候选；仅完成评估，未做修改"
        else:
            report["reason"] = "模型未返回有效候选（过短或不是 JSON）；未做修改"
        return report

    after = evaluate_text(candidate, cases)
    report["after"] = after.as_dict()

    if after.ratio <= before.ratio:
        report["reason"] = (
            f"候选未提升（{before.ratio:.0%} → {after.ratio:.0%}），按门禁拒绝"
        )
        return report

    # Guard: an edit must not drop any existing hard rule marker.
    if current.count("禁止") > candidate.count("禁止"):
        report["reason"] = "候选删除了「禁止」类硬规则，按门禁拒绝"
        return report

    report["accepted"] = True
    report["reason"] = f"验证提升 {before.ratio:.0%} → {after.ratio:.0%}，已采纳"

    if apply:
        out_dir = ARTIFACT_DIR / name
        out_dir.mkdir(parents=True, exist_ok=True)
        best = out_dir / "best_skill.md"
        best.write_text(candidate, encoding="utf-8")
        report["artifact"] = str(best)
    else:
        report["candidate_preview"] = candidate[:400]
        report["reason"] += "（未写入，加 --apply 落盘）"
    return report


def render(report: dict) -> str:
    if not report.get("ok", True):
        return f"SkillOpt：{report.get('reason')}"
    lines = [f"SkillOpt · {report['skill']}", ""]
    before = report["before"]
    lines.append(f"当前得分：{before['passed']}/{before['total']}"
                 f"（{before['ratio']:.0%}，跳过 {before['skipped']} 条需要模型的用例）")
    for result in before["results"]:
        if result["skipped"]:
            continue
        mark = "OK " if result["passed"] else "FAIL"
        lines.append(f"  {mark} {result['case_id']}：{result['detail']}")
    lines.append("")
    lines.append(f"结论：{report['reason']}")
    if report.get("after"):
        after = report["after"]
        lines.append(
            f"候选得分：{after['passed']}/{after['total']}（{after['ratio']:.0%}）"
        )
    if report.get("artifact"):
        lines.append(f"产物：{report['artifact']}")
    lines.append("")
    lines.append("> 编辑只在验证分数严格提升时采纳；模型说得再好听也不算证据。")
    return "\n".join(lines)
