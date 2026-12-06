"""One-screen project status: what exists, what ran, what is still open."""

from __future__ import annotations

import json
from pathlib import Path

from .runner import latest_run
from .store import meta_dir, read_json
from .trace import check as trace_check
from .trace import load_cases


def gather(root: Path) -> dict:
    meta = meta_dir(root)
    sources = sorted((meta / "sources").glob("*/meta.json")) if (meta / "sources").is_dir() else []
    points = read_json(meta / "points" / "points.json", {"points": []})["points"]
    cases = load_cases(root)
    run = latest_run(root)

    security = None
    runs_dir = meta / "runs"
    if runs_dir.is_dir():
        files = sorted(runs_dir.glob("*/security.json"))
        if files:
            security = json.loads(files[-1].read_text(encoding="utf-8"))

    journals = sorted((meta / "agent").glob("*.jsonl")) if (meta / "agent").is_dir() else []

    return {
        "root": str(root),
        "sources": len(sources),
        "points": len(points),
        "cases": len(cases),
        "write_cases": sum(1 for c in cases if c.get("write")),
        "last_run": {
            "run_id": (run or {}).get("run_id"),
            "counts": (run or {}).get("counts"),
            "pass_rate": (run or {}).get("pass_rate"),
        }
        if run
        else None,
        "last_security": {
            "run_id": (security or {}).get("run_id"),
            "severity": (security or {}).get("severity_counts"),
            "total": (security or {}).get("total"),
        }
        if security
        else None,
        "agent_sessions": len(journals),
        "orphans": trace_check(root, run, cases),
    }


def render(state: dict) -> str:
    lines = ["ONE TRUTH · 项目状态", ""]
    lines.append(f"项目根：{state['root']}")
    lines.append("")
    lines.append(f"来源文档：{state['sources']} 份")
    lines.append(f"需求点：{state['points']} 个")
    lines.append(f"用例：{state['cases']} 条（写操作 {state['write_cases']} 条）")
    lines.append("")

    run = state["last_run"]
    if run:
        counts = run["counts"] or {}
        detail = "，".join(f"{k}={v}" for k, v in counts.items() if v)
        lines.append(f"最近运行：{run['run_id']}")
        lines.append(f"  {detail}；通过率 {run['pass_rate']}")
    else:
        lines.append("最近运行：无（先执行 ott run）")

    sec = state["last_security"]
    if sec:
        sev = "，".join(f"{k}={v}" for k, v in (sec["severity"] or {}).items() if v)
        lines.append(f"最近安全扫描：{sec['run_id']}（{sev}，共 {sec['total']} 项）")
    else:
        lines.append("最近安全扫描：无（ott secure --demo 可看效果）")

    lines.append(f"agent 会话：{state['agent_sessions']} 个（.onetruth/agent/）")
    lines.append("")
    if state["orphans"]:
        lines.append(f"追溯链：{len(state['orphans'])} 处断链（ott trace 查看详情）")
    else:
        lines.append("追溯链：完整")
    return "\n".join(lines)


def as_json(state: dict) -> str:
    return json.dumps(state, ensure_ascii=False, indent=2)
