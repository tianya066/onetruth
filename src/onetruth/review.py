"""Structured review for requirements, test plans and code diffs.

Deterministic rules first, model second. Every finding carries a location and a
concrete fix, so a reviewer can act on it without re-reading the whole document.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

SEVERITIES = ("high", "medium", "low")

# Wording that makes a requirement untestable.
VAGUE_WORDS = (
    "尽量", "适当", "合理", "友好", "快速", "流畅", "优化", "等等", "若干",
    "比较好的", "差不多的", "尽快", "酌情", "视情况",
)
# Requirements should say what happens when things go wrong.
ERROR_HINTS = ("失败", "错误", "异常", "拒绝", "超时", "无效", "非法", "error", "invalid")
# And what the limits are.
BOUNDARY_HINTS = ("最大", "最小", "上限", "下限", "超过", "不超过", "长度", "次数", "条", "上限")
# Vague quantifiers without a number.
NAKED_QUANTIFIER = re.compile(r"(若干|多条|大量|一些|少许|部分)")

SECRET_PATTERNS = (
    re.compile(r"(?i)(api[_-]?key|secret|token|password|passwd|pwd)\s*[:=]\s*['\"][^'\"]{6,}"),
    re.compile(r"-----BEGIN (RSA |EC )?PRIVATE KEY-----"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
)
RISKY_CODE = (
    ("CODE-EVAL-01", re.compile(r"\beval\s*\("), "high",
     "eval 执行动态代码", "改用显式解析或白名单分发"),
    ("CODE-EXEC-01", re.compile(r"\bexec\s*\("), "high",
     "exec 执行动态代码", "同上"),
    ("CODE-EXCEPT-01", re.compile(r"except\s*:\s*$", re.MULTILINE), "medium",
     "裸 except", "捕获具体异常类型"),
    ("CODE-SWALLOW-01", re.compile(r"except\s+Exception\s*:\s*\n\s*pass"), "medium",
     "吞掉所有异常", "至少记录日志或重新抛出"),
    ("CODE-MUTABLE-01", re.compile(r"def\s+\w+\s*\([^)]*=\s*(\[\]|\{\})"), "medium",
     "可变默认参数", "改用 None 并在函数内初始化"),
    ("CODE-SHELL-01", re.compile(r"shell\s*=\s*True"), "high",
     "shell=True 命令注入风险", "传列表参数并校验输入"),
    ("CODE-TLS-01", re.compile(r"verify\s*=\s*False"), "high",
     "关闭 TLS 校验", "保持校验，或固定自签证书"),
    ("CODE-TODO-01", re.compile(r"todo|fixme|hack", re.IGNORECASE), "low",
     "遗留标记", "登记为 issue 或立即处理"),
)


@dataclass
class Finding:
    id: str
    severity: str
    title: str
    detail: str
    location: str = ""
    fix: str = ""
    source: str = "rule"
    needs_review: bool = False

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "severity": self.severity,
            "title": self.title,
            "detail": self.detail,
            "location": self.location,
            "fix": self.fix,
            "source": self.source,
            "needs_review": self.needs_review,
        }


@dataclass
class ReviewResult:
    kind: str
    target: str
    findings: list[Finding] = field(default_factory=list)
    stats: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "kind": self.kind,
            "target": self.target,
            "stats": self.stats,
            "findings": [f.as_dict() for f in self.findings],
        }


def review_requirement(text: str, name: str = "requirement") -> ReviewResult:
    lines = text.splitlines()
    findings: list[Finding] = []

    for index, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        hit = [w for w in VAGUE_WORDS if w in stripped]
        if hit:
            findings.append(Finding(
                "REQ-VAGUE-01", "medium",
                f"不可测的表述：{'、'.join(hit)}",
                stripped[:120],
                location=f"{name}:{index}",
                fix="改成可观察的判定条件（具体数值、状态或错误码）",
            ))
        quant = NAKED_QUANTIFIER.search(stripped)
        if quant:
            findings.append(Finding(
                "REQ-QUANT-02", "low",
                f"模糊数量词「{quant.group(1)}」",
                stripped[:120],
                location=f"{name}:{index}",
                fix="给出确切数字或范围",
            ))

    body = text.lower()
    if not any(word in body for word in ERROR_HINTS):
        findings.append(Finding(
            "REQ-ERROR-03", "high",
            "需求未描述任何异常路径",
            "全文没有出现失败/错误/拒绝/超时等词",
            location=name,
            fix="补一节「异常与错误处理」，写明错误码与用户可见结果",
        ))
    if not any(word in body for word in BOUNDARY_HINTS):
        findings.append(Finding(
            "REQ-BOUNDARY-04", "medium",
            "需求未描述任何边界或上限",
            "没有最大长度、次数、金额上限等约束",
            location=name,
            fix="补边界值；没有边界的字段容易在上线后出问题",
        ))
    if "待确认" not in body and "?" not in body and "？" not in body:
        findings.append(Finding(
            "REQ-OPEN-05", "low",
            "需求没有列出待确认项",
            "通常意味着歧义被忽略了，而不是真的没有",
            location=name,
            fix="显式列出歧义点，哪怕最后结论是「按现状」",
        ))

    return ReviewResult(
        kind="requirement",
        target=name,
        findings=findings,
        stats={"lines": len(lines), "findings": len(findings)},
    )


def review_code(text: str, name: str = "diff") -> ReviewResult:
    lines = text.splitlines()
    findings: list[Finding] = []

    for index, line in enumerate(lines, start=1):
        for rule_id, pattern, severity, title, fix in RISKY_CODE:
            if pattern.search(line):
                findings.append(Finding(
                    rule_id, severity, title,
                    line.strip()[:140],
                    location=f"{name}:{index}",
                    fix=fix,
                ))
        for pattern in SECRET_PATTERNS:
            if pattern.search(line):
                findings.append(Finding(
                    "CODE-SECRET-01", "high",
                    "疑似硬编码凭据",
                    "命中的行已折叠，避免二次泄露",
                    location=f"{name}:{index}",
                    fix="改用环境变量或凭据管理，并轮换已泄露的值",
                ))
                break

    return ReviewResult(
        kind="code",
        target=name,
        findings=findings,
        stats={"lines": len(lines), "findings": len(findings)},
    )


def review_plan(text: str, name: str = "plan") -> ReviewResult:
    findings: list[Finding] = []
    body = text.lower()
    if "回滚" not in body:
        findings.append(Finding("PLAN-ROLLBACK-01", "high", "测试计划没有回滚方案",
                                "出现阻断问题时如何恢复环境未说明", name,
                                "补回滚步骤与触发条件"))
    if "数据" not in body and "fixture" not in body:
        findings.append(Finding("PLAN-DATA-01", "medium", "没有说明测试数据来源",
                                "数据从哪来、用完怎么清理未写", name,
                                "写明造数方式与清理责任"))
    if "环境" not in body:
        findings.append(Finding("PLAN-ENV-01", "high", "没有说明目标环境",
                                "测试环境、版本、配置未写", name,
                                "明确环境与版本，写进报告头"))
    if "通过标准" not in body and "验收" not in body:
        findings.append(Finding("PLAN-DONE-01", "high", "没有定义完成标准",
                                "什么算测完没有说清", name,
                                "写明通过标准与阻断项清单"))
    return ReviewResult("plan", name, findings, {"lines": len(text.splitlines()),
                                                 "findings": len(findings)})


def review_file(path: Path, kind: str | None = None) -> ReviewResult:
    text = path.read_text(encoding="utf-8", errors="replace")
    suffix = path.suffix.lower()
    if kind is None:
        if suffix in (".diff", ".patch"):
            kind = "code"
        elif "plan" in path.name.lower() or "计划" in path.name:
            kind = "plan"
        else:
            kind = "requirement"
    if kind == "code":
        return review_code(text, path.name)
    if kind == "plan":
        return review_plan(text, path.name)
    return review_requirement(text, path.name)


def enrich_with_ai(result: ReviewResult, text: str, llm) -> ReviewResult:
    """Add model-proposed findings. They are explicitly marked as unverified.

    The model cannot remove or downgrade a rule-based finding, and every AI
    finding carries `source="ai"` + `needs_review=True`.
    """
    if llm is None or not llm.available():
        result.stats["ai"] = "未启用（未配置模型）"
        return result

    prompt_path = Path(__file__).parent / "prompts" / "review.md"
    system = prompt_path.read_text(encoding="utf-8") if prompt_path.is_file() else ""
    payload = f"kind: {result.kind}\n\nmaterial:\n{text[:12000]}"
    out = llm.chat_json(system, payload)
    if not out or not isinstance(out.get("findings"), list):
        result.stats["ai"] = "模型未返回有效结果"
        return result

    added = 0
    for index, item in enumerate(out["findings"][:10], start=1):
        severity = str(item.get("severity", "medium")).lower()
        if severity not in SEVERITIES:
            severity = "medium"
        quote = str(item.get("quote") or "")
        if not quote:
            # No quote means we cannot verify it against the material: drop it.
            continue
        result.findings.append(Finding(
            id=f"AI-{index:02d}",
            severity=severity,
            title=str(item.get("title") or "AI 发现"),
            detail=str(item.get("detail") or ""),
            location=result.target,
            fix=str(item.get("fix") or ""),
            source="ai",
            needs_review=True,
        ))
        added += 1

    result.stats["ai"] = f"新增 {added} 条（需人工确认）"
    if out.get("open_questions"):
        result.stats["ai_open_questions"] = out["open_questions"][:5]
    return result


def render(result: ReviewResult) -> str:
    lines = [f"评审：{result.target}（{result.kind}）", ""]
    if not result.findings:
        lines.append("未发现问题。")
    else:
        lines.append(f"共 {len(result.findings)} 项：")
        lines.append("")
        for finding in sorted(result.findings,
                              key=lambda f: SEVERITIES.index(f.severity)):
            tag = " · AI" if finding.source == "ai" else ""
            lines.append(f"[{finding.severity}] {finding.id} {finding.title}{tag}")
            if finding.location:
                lines.append(f"    位置：{finding.location}")
            if finding.detail:
                lines.append(f"    证据：{finding.detail}")
            if finding.fix:
                lines.append(f"    建议：{finding.fix}")
            if finding.needs_review:
                lines.append("    状态：待人工确认（AI 产出，未验证）")
    if result.stats.get("ai"):
        lines.append("")
        lines.append(f"AI 参与：{result.stats['ai']}")
        for question in result.stats.get("ai_open_questions") or []:
            lines.append(f"  ? {question}")
    return "\n".join(lines)
