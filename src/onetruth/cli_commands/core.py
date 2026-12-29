"""核心流程：初始化、摄取、用例生成、执行、报告、追溯、自然语言驱动。

由 cli.py 拆分而来，行为与拆分前一致。
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from .. import report as report_mod
from ..casegen import template
from ..demo import DEMO_CASES, DEMO_OPENAPI, DEMO_REQUIREMENT
from ..ingest import docs
from ..ingest import openapi as openapi_mod
from ..runner import latest_run
from ..runner import run as run_cases
from ..store import ensure_dir, init_project, meta_dir, project_root, read_json, write_json
from ..trace import check as trace_check
from ..trace import load_cases
from .common import _env, _open, _summary_line


def cmd_init(args) -> int:
    root = Path(args.path or Path.cwd()).resolve()
    if args.name != "demo":
        meta = init_project(root, args.name)
        print(f"已初始化项目：{meta}")
        print("下一步：ott ingest <需求文档或 OpenAPI>")
        return 0

    meta = init_project(root, "demo")
    src = ensure_dir(meta / "sources")
    req = src / "demo-requirement.md"
    req.write_text(DEMO_REQUIREMENT, encoding="utf-8")
    api = src / "demo-openapi.json"
    write_json(api, DEMO_OPENAPI)
    write_json(meta / "cases" / "cases.json", DEMO_CASES)
    write_json(meta / "cases" / "draft.json", {"cases": DEMO_CASES["cases"], "open_questions": []})

    print(f"已生成示例项目：{root}")
    for rel in (
        ".onetruth/sources/demo-requirement.md",
        ".onetruth/sources/demo-openapi.json",
        ".onetruth/cases/cases.json",
    ):
        print(f"  + {rel}")
    print()
    print("下一步：ott run --demo")
    return 0

def cmd_ingest(args) -> int:
    root = project_root()
    meta = meta_dir(root)
    results = []

    for raw in args.paths:
        path = Path(raw)
        if path.suffix.lower() in (".json", ".yaml", ".yml"):
            contract = openapi_mod.read_contract(path)
            source_id = contract["source_id"]
            ensure_dir(meta / "sources" / source_id)
            write_json(meta / "sources" / source_id / "meta.json", {
                "source_id": source_id,
                "kind": "openapi",
                "path": str(path),
                "sha256": contract["sha256"],
                "version": contract["version"],
            })
            write_json(meta / "parsed" / source_id / "endpoints.json", contract)
            points = openapi_mod.extract_points(contract)
            results.append((source_id, f"OpenAPI v{contract['version']}", len(points)))
        else:
            doc = docs.read_document(path)
            source_id = doc["source_id"]
            ensure_dir(meta / "sources" / source_id)
            write_json(meta / "sources" / source_id / "meta.json", {
                "source_id": source_id,
                "kind": doc["kind"],
                "path": doc["path"],
                "sha256": doc["sha256"],
            })
            write_json(meta / "parsed" / source_id / "source.json", doc)
            points = docs.extract_points(doc)
            results.append((source_id, f"{doc['kind']} · {len(doc['sections'])} 节", len(points)))

        existing = read_json(meta / "points" / "points.json", {"points": []})
        known = {p["id"] for p in existing["points"]}
        existing["points"].extend([p for p in points if p["id"] not in known])
        write_json(meta / "points" / "points.json", existing)

    for source_id, desc, count in results:
        print(f"摄取 {source_id}：{desc} → {count} 个需求点")
    total = len(read_json(meta / "points" / "points.json", {"points": []})["points"])
    print(f"需求点累计：{total}")
    print("下一步：ott casegen")
    return 0

def cmd_casegen(args) -> int:
    root = project_root()
    meta = meta_dir(root)
    points = read_json(meta / "points" / "points.json", {"points": []})["points"]
    if not points:
        print("没有需求点。先执行 ott ingest <文档>，或 ott init demo。", file=sys.stderr)
        return 2

    endpoints: list[dict] = []
    for parsed in (meta / "parsed").glob("*/endpoints.json"):
        endpoints.extend(read_json(parsed, {"endpoints": []}).get("endpoints", []))

    draft = template.generate(points, endpoints, args.depth)
    write_json(meta / "cases" / "draft.json", draft)

    print(f"草稿：{len(draft['cases'])} 条（depth={args.depth}）")
    for q in draft["open_questions"]:
        print(f"  ? {q}")
    print("草稿是未评审状态，不会自动进入用例库。")

    if args.accept:
        write_json(meta / "cases" / "cases.json", {"cases": draft["cases"]})
        print(f"已入库：{len(draft['cases'])} 条")
    else:
        print("确认后执行：ott casegen --accept")
    return 0

def cmd_run(args) -> int:
    root = project_root()
    meta = meta_dir(root)

    if args.demo:
        from ..demo_server import DemoServer

        with DemoServer() as server:
            cases = load_cases(root)
            if not cases:
                write_json(meta / "cases" / "cases.json", DEMO_CASES)
                cases = DEMO_CASES["cases"]
            summary = run_cases(cases, server.base_url, root, _env(args), workers=args.workers)
    else:
        cases = load_cases(root)
        if not cases:
            print("用例库为空。先 ott init demo 或 ott casegen --accept。", file=sys.stderr)
            return 2
        base_url = args.base_url or os.environ.get("ONETRUTH_BASE_URL")
        if not base_url:
            print("缺少 --base-url（或环境变量 ONETRUTH_BASE_URL）。", file=sys.stderr)
            return 2
        summary = run_cases(cases, base_url, root, _env(args), workers=args.workers)

    print(_summary_line(summary))
    md = report_mod.write_report(root, summary)
    print(f"报告：{md}")
    if args.open:
        _open(md)
    if args.expect_fail:
        # Demo / CI use: failures are the subject under test, not a build error.
        return 0
    return 0 if summary["counts"].get("FAIL", 0) == 0 else 1

def cmd_report(args) -> int:
    root = project_root()
    summary = latest_run(root)
    if not summary:
        print("没有运行记录。先 ott run。", file=sys.stderr)
        return 2
    md = report_mod.write_report(root, summary)
    print(f"报告：{md}")
    if args.print:
        print()
        print(md.read_text(encoding="utf-8"))
    return 0

def cmd_trace(args) -> int:
    root = project_root()
    cases = load_cases(root)
    summary = latest_run(root)
    problems = trace_check(root, summary, cases)

    if not problems:
        print(f"追溯链完整：{len(cases)} 条用例，无孤儿。")
        return 0

    print(f"发现 {len(problems)} 处断链：", file=sys.stderr)
    for p in problems:
        print(f"  - {p}", file=sys.stderr)
    return 3

def cmd_do(args) -> int:
    from ..agent import Agent
    from ..llm import LLM

    llm = LLM()
    if args.no_ai:
        llm.config.base_url = ""
    agent = Agent(project_root(), llm=llm)
    run = agent.do(args.goal, max_steps=args.max_steps, demo=args.demo, base_url=args.base_url)

    if args.json:
        print(
            json.dumps(
                {
                    "goal": run.goal,
                    "finished": run.finished,
                    "summary": run.summary,
                    "next": run.next_hint,
                    "steps": [s.as_dict() for s in run.steps],
                    "llm": llm.usage.as_dict(),
                    "journal": str(run.journal),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0 if run.finished else 1

    print(f"目标：{run.goal}")
    print()
    for step in run.steps:
        mark = "OK " if step.ok else "ERR"
        src = "AI " if step.source == "ai" else "规则"
        print(f"[{step.n}] {mark} {src} · {step.action}")
        if step.thought:
            print(f"    理由：{step.thought}")
        print(f"    结果：{step.result}")
    print()
    print(f"结论：{run.summary}")
    if run.next_hint:
        print(f"下一步：{run.next_hint}")
    if not llm.available():
        print()
        print(f"（{llm.disabled_reason()}）")
    elif llm.usage.calls:
        print(f"（模型调用 {llm.usage.calls} 次，tokens {llm.usage.total_tokens}）")
    return 0 if run.finished else 1
