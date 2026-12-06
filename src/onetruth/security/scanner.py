"""Run security checks under a declared scope and persist findings."""

from __future__ import annotations

import json
import time
from pathlib import Path

from ..store import ensure_dir, meta_dir, new_run_id, write_json
from .checks import SEVERITIES, Finding, run_checks
from .scope import Scope, require

SEVERITY_ZH = {
    "critical": "严重",
    "high": "高",
    "medium": "中",
    "low": "低",
    "info": "提示",
}


def scan(base: str, scope: Scope, root: Path) -> dict:
    require(scope, base)
    started = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    findings = run_checks(base)

    severity_counts = {s: 0 for s in SEVERITIES}
    state_counts: dict[str, int] = {}
    for f in findings:
        severity_counts[f.severity] = severity_counts.get(f.severity, 0) + 1
        state_counts[f.state] = state_counts.get(f.state, 0) + 1

    summary = {
        "run_id": new_run_id(),
        "kind": "security",
        "target": base,
        "scope": {
            "targets": scope.targets,
            "environment": scope.environment,
            "note": scope.note,
            "expires": scope.expires,
        },
        "started_at": started,
        "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "severity_counts": severity_counts,
        "state_counts": state_counts,
        "total": len(findings),
        "findings": [f.as_dict() for f in findings],
    }

    run_dir = ensure_dir(meta_dir(root) / "runs" / summary["run_id"])
    write_json(run_dir / "security.json", summary)
    return summary


def render(summary: dict) -> str:
    lines = ["# 安全测试报告", ""]
    lines.append(f"- 运行号：`{summary['run_id']}`")
    lines.append(f"- 目标：`{summary['target']}`")
    lines.append(f"- 授权范围：{', '.join(summary['scope']['targets'])}"
                 f"（环境 {summary['scope']['environment']}）")
    lines.append(f"- 完成时间：{summary['finished_at']}")
    lines.append("")

    lines.append("## 一、按严重度汇总")
    lines.append("")
    lines.append("| 严重度 | 数量 |")
    lines.append("|---|---:|")
    for sev in SEVERITIES:
        lines.append(f"| {SEVERITY_ZH[sev]} ({sev}) | {summary['severity_counts'].get(sev, 0)} |")
    lines.append("")

    lines.append("## 二、按状态汇总")
    lines.append("")
    lines.append("| 状态 | 数量 | 说明 |")
    lines.append("|---|---:|---|")
    explain = {
        "FAIL": "确认存在该问题",
        "OBSERVATION": "行为存在，但是否为缺陷取决于设计口径",
        "NOT_RUN": "前置不满足或检查未执行",
    }
    for state, count in summary["state_counts"].items():
        lines.append(f"| {state} | {count} | {explain.get(state, '')} |")
    lines.append("")

    lines.append("## 三、发现明细")
    lines.append("")
    if not summary["findings"]:
        lines.append("未发现问题（在本次检查范围内）。")
        lines.append("")
        lines.append("> 未发现问题不等于安全。范围外的接口、业务逻辑漏洞与权限矩阵不在这些检查内。")
    for f in sorted(summary["findings"], key=lambda x: SEVERITIES.index(x["severity"])):
        lines.append(f"### [{SEVERITY_ZH.get(f['severity'], f['severity'])}] {f['id']} · {f['title']}")
        lines.append("")
        lines.append(f"- 状态：**{f['state']}**")
        lines.append(f"- 详情：{f['detail']}")
        if f.get("remediation"):
            lines.append(f"- 修复建议：{f['remediation']}")
        if f.get("refs"):
            lines.append(f"- 参考：{', '.join(f['refs'])}")
        if f.get("evidence"):
            snippet = json.dumps(f["evidence"], ensure_ascii=False)
            lines.append(f"- 证据：`{snippet[:300]}`")
        lines.append("")

    lines.append("## 四、本次不覆盖")
    lines.append("")
    lines.append("- 业务逻辑漏洞（越权矩阵、状态机绕过）需要专门用例，不在通用扫描内。")
    lines.append("- 破坏性测试（写入、上传、拒绝服务）默认不执行。")
    lines.append("- 供应链与依赖漏洞请使用专用工具（SCA）。")
    lines.append("")
    return "\n".join(lines)


def write_report(root: Path, summary: dict) -> Path:
    out = ensure_dir(meta_dir(root) / "reports") / f"security-{summary['run_id']}.md"
    out.write_text(render(summary), encoding="utf-8")
    return out


def demo_scope(target: str) -> Scope:
    return Scope(
        authorized=True,
        targets=[target],
        environment="test",
        note="内置示例服务，仅本机回环地址",
        max_requests=200,
    )
