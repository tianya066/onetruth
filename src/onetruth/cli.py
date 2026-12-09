"""ONE TRUTH command line: ott."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from . import __version__
from . import doctor as doctor_mod
from . import report as report_mod
from .casegen import template
from .demo import DEMO_CASES, DEMO_OPENAPI, DEMO_REQUIREMENT
from .ingest import docs, openapi as openapi_mod
from .runner import latest_run, run as run_cases
from .store import (
    ensure_dir,
    init_project,
    meta_dir,
    new_id,
    project_root,
    read_json,
    write_json,
)
from .trace import check as trace_check
from .trace import load_cases


# --------------------------------------------------------------------- init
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
    print("")
    print("下一步：ott run --demo")
    return 0


# ------------------------------------------------------------------- ingest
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


# ------------------------------------------------------------------ casegen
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


# ---------------------------------------------------------------------- run
def cmd_run(args) -> int:
    root = project_root()
    meta = meta_dir(root)

    if args.demo:
        from .demo_server import DemoServer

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


def _env(args) -> dict:
    env = dict(os.environ)
    for key in args.env or []:
        if "=" in key:
            k, v = key.split("=", 1)
            env[k] = v
    return env


def _summary_line(summary: dict) -> str:
    counts = summary["counts"]
    parts = [f"{k}={v}" for k, v in counts.items() if v]
    return (
        f"运行 {summary['run_id']} 完成："
        + "，".join(parts)
        + f"；通过率 {summary['pass_rate']}（{summary['total']} 条）"
    )


def _open(path: Path) -> None:
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            os.system(f'open "{path}"')
        else:
            os.system(f'xdg-open "{path}"')
    except Exception:
        pass


def _open_url(url: str) -> None:
    try:
        if sys.platform.startswith("win"):
            os.startfile(url)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            os.system(f'open "{url}"')
        else:
            os.system(f'xdg-open "{url}"')
    except Exception:
        pass


# ------------------------------------------------------------------- report
def cmd_report(args) -> int:
    root = project_root()
    summary = latest_run(root)
    if not summary:
        print("没有运行记录。先 ott run。", file=sys.stderr)
        return 2
    md = report_mod.write_report(root, summary)
    print(f"报告：{md}")
    if args.print:
        print("")
        print(md.read_text(encoding="utf-8"))
    return 0


# -------------------------------------------------------------------- trace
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


# ----------------------------------------------------------------------- do
def cmd_do(args) -> int:
    from .agent import Agent
    from .llm import LLM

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
    print("")
    for step in run.steps:
        mark = "OK " if step.ok else "ERR"
        src = "AI " if step.source == "ai" else "规则"
        print(f"[{step.n}] {mark} {src} · {step.action}")
        if step.thought:
            print(f"    理由：{step.thought}")
        print(f"    结果：{step.result}")
    print("")
    print(f"结论：{run.summary}")
    if run.next_hint:
        print(f"下一步：{run.next_hint}")
    if not llm.available():
        print("")
        print(f"（{llm.disabled_reason()}）")
    elif llm.usage.calls:
        print(f"（模型调用 {llm.usage.calls} 次，tokens {llm.usage.total_tokens}）")
    return 0 if run.finished else 1


# ------------------------------------------------------------------- secure
def cmd_secure(args) -> int:
    from .security import demo_server as sec_demo
    from .security import scanner
    from .security.scope import ScopeError, load_scope

    root = project_root()

    try:
        if args.demo:
            with sec_demo.InsecureDjangoServer() as server:
                scope = scanner.demo_scope(server.base_url)
                summary = scanner.scan(server.base_url, scope, root)
        else:
            if not args.target:
                print("缺少 --target（或用 --demo 扫描内置示例服务）。", file=sys.stderr)
                return 2
            scope = load_scope(args.scope)
            summary = scanner.scan(args.target, scope, root)
    except ScopeError as exc:
        print(f"拒绝执行：{exc}", file=sys.stderr)
        return 4

    sev = summary["severity_counts"]
    print(
        "安全扫描完成："
        + "，".join(f"{k}={v}" for k, v in sev.items() if v)
        + f"；共 {summary['total']} 项"
    )
    for finding in sorted(summary["findings"], key=lambda f: f["severity"]):
        if finding["severity"] in ("critical", "high"):
            print(f"  [{finding['severity']}] {finding['id']} {finding['title']}")

    md = scanner.write_report(root, summary)
    print(f"报告：{md}")

    if args.fail_on != "none":
        threshold = ("critical",) if args.fail_on == "critical" else ("critical", "high")
        if any(f["state"] == "FAIL" and f["severity"] in threshold for f in summary["findings"]):
            return 1
    return 0


# ------------------------------------------------------------------- status
def cmd_status(args) -> int:
    from . import status as status_mod
    from .store import find_project

    root = find_project()
    if root is None:
        print("当前目录不在 OTT 项目内。先执行 ott init demo。", file=sys.stderr)
        return 2
    state = status_mod.gather(root)
    print(status_mod.as_json(state) if args.json else status_mod.render(state))
    return 0


# --------------------------------------------------------------------- eval
def cmd_eval(args) -> int:
    import json as _json

    from . import evaluate
    from .store import find_project

    root = find_project()
    results = evaluate.run_all(root)
    failed = [r for r in results if not r.ok]

    if args.json:
        print(_json.dumps(
            [{"name": r.name, "ok": r.ok, "detail": r.detail} for r in results],
            ensure_ascii=False,
            indent=2,
        ))
    else:
        print("ONE TRUTH · 自检")
        print("")
        for r in results:
            print(f"  {'OK ' if r.ok else 'FAIL'} {r.name}: {r.detail}")
        print("")
        print(f"结论：{len(results) - len(failed)}/{len(results)} 通过")
    return 0 if not failed else 3


# -------------------------------------------------------------------- caps
def cmd_caps(args) -> int:
    from .adapters import base as adapter_base

    caps = adapter_base.capabilities()
    if args.json:
        print(
            json.dumps([c.as_dict() for c in caps], ensure_ascii=False, indent=2)
        )
        return 0
    print(adapter_base.render_matrix(caps))
    return 0


# ----------------------------------------------------------------- locator
def cmd_locator(args) -> int:
    from .adapters.dom import Dom
    from .demo_web import DEMO_HTML, LOCATOR_DEMO
    from .locators import Locator
    from .locators import resolve as resolve_locator

    dom = Dom(DEMO_HTML)
    rows = []
    failed = 0
    for spec in LOCATOR_DEMO:
        locator = Locator.from_dict(spec["locate"])
        result = resolve_locator(locator, dom)
        expected = spec.get("expect_level")
        blocked_expected = spec.get("expect_blocked", False)

        if blocked_expected:
            ok = (not result.ok) and "坐标" in (result.reason or "")
        elif expected:
            ok = result.ok and result.level == expected
        else:
            ok = not result.ok
        if not ok:
            failed += 1

        rows.append(
            {
                "id": spec["id"],
                "title": spec["title"],
                "ok": ok,
                "level": result.level,
                "degraded": result.degraded,
                "skipped": result.skipped,
                "reason": result.reason,
                "expected": expected or ("blocked" if blocked_expected else "not-found"),
            }
        )

    if args.json:
        print(json.dumps({"ok": failed == 0, "rows": rows}, ensure_ascii=False, indent=2))
        return 0 if failed == 0 else 1

    print("Locator 降级链验证（离线 DOM，无需浏览器）")
    print("")
    print("| 用例 | 命中级别 | 降级 | 跳过 | 预期 | 结果 |")
    print("|---|---|---|---|---|---|")
    for row in rows:
        skipped = "→".join(row["skipped"]) or "—"
        level = row["level"] or "—"
        print(
            f"| {row['id']} | {level} | {'是' if row['degraded'] else '否'} | "
            f"{skipped} | {row['expected']} | {'OK' if row['ok'] else 'FAIL'} |"
        )
    print("")
    print(f"结论：{len(rows) - failed}/{len(rows)} 通过")
    if failed:
        for row in rows:
            if not row["ok"]:
                print(f"  FAIL {row['id']}：{row['reason'] or '级别不符'}")
    return 0 if failed == 0 else 1


# --------------------------------------------------------------- run web demo
def cmd_run_web(args) -> int:
    from .adapters.web import WebAdapter
    from .demo_web import LOCATOR_DEMO, WebDemoServer

    specs = {spec["id"]: spec for spec in LOCATOR_DEMO}
    cases = [
        {
            "id": spec["id"],
            "title": spec["title"],
            "target": "web",
            "source_point": "REQ-web",
            "steps": [{"action": "expect_visible", "locate": spec["locate"]}],
        }
        for spec in LOCATOR_DEMO
    ]

    available, reason = WebAdapter.available()
    with WebDemoServer() as server:
        if not available:
            print(f"Web 适配器不可用：{reason}")
            print("")
            print("这些用例将记为 NOT_RUN（不是失败）。离线定位链可用：ott locator --demo")
            return 0
        results = WebAdapter().run_cases(cases, server.base_url)

    # Negative controls: a case that expects "not found" passes when it is not found.
    for result in results:
        spec = specs.get(result["case_id"], {})
        if spec.get("expect_not_found") and result["verdict"] == "FAIL" and "未命中" in result["reason"]:
            result["verdict"] = "PASS"
            result["reason"] = "负向用例：元素按预期未命中"
        if spec.get("expect_blocked") and result["verdict"] == "BLOCKED":
            result["reason"] = "负向用例：写操作按规则被拒绝降级"

    counts: dict[str, int] = {}
    for r in results:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
        print(f"  [{r['verdict']}] {r['case_id']} {r['title']} — {r['reason']}")
    print("")
    print("汇总：" + "，".join(f"{k}={v}" for k, v in counts.items()))
    return 0 if counts.get("FAIL", 0) == 0 else 1


# ----------------------------------------------------------------------- h5
def cmd_run_h5(args) -> int:
    from .adapters.h5 import H5Adapter
    from .demo_web import LOCATOR_DEMO, WebDemoServer

    specs = {spec["id"]: spec for spec in LOCATOR_DEMO}
    cases = [
        {
            "id": spec["id"],
            "title": spec["title"],
            "target": "h5",
            "source_point": "REQ-h5",
            "steps": [{"action": "expect_visible", "locate": spec["locate"]}],
        }
        for spec in LOCATOR_DEMO
    ]

    adapter = H5Adapter(args.device)
    available, reason = adapter.available()
    with WebDemoServer() as server:
        if not available:
            print(f"H5 适配器不可用：{reason}")
            print("这些用例将记为 NOT_RUN（不是失败）。")
            return 0
        results = adapter.run_cases(cases, server.base_url)

    for result in results:
        spec = specs.get(result["case_id"], {})
        if spec.get("expect_not_found") and result["verdict"] == "FAIL" and "未命中" in result["reason"]:
            result["verdict"] = "PASS"
            result["reason"] = "负向用例：元素按预期未命中"

    counts: dict[str, int] = {}
    for r in results:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
        print(f"  [{r['verdict']}] {r['case_id']} {r['title']} — {r['reason']}")
    print("")
    print(f"设备：{args.device}（{H5Adapter(args.device).profile['viewport']}）")
    print("汇总：" + "，".join(f"{k}={v}" for k, v in counts.items()))
    return 0 if counts.get("FAIL", 0) == 0 else 1


# ----------------------------------------------------------------- mp probe
def cmd_mp(args) -> int:
    from .adapters.miniprogram import DOC_URL, INSTALL, MiniprogramAdapter

    adapter = MiniprogramAdapter(Path(args.project) if args.project else None)
    st = adapter.status_snapshot()
    available, reason = adapter.available()
    skill_desc = st.skill.describe() if st.skill else "未找到"

    if args.json:
        print(json.dumps(
            {
                "wechatide": st.cli,
                "skill": skill_desc,
                "skill_version": st.skill.version if st.skill else None,
                "tools": len(st.skill.tools) if st.skill else 0,
                "logged_in": st.logged_in,
                "pending_task": st.pending,
                "available": available,
                "reason": reason,
            },
            ensure_ascii=False,
            indent=2,
        ))
        return 0 if available else 3

    print("微信小程序运行前置检查（wechatide Skills）")
    print("")
    print(f"  wechatide：{st.cli or '未找到'}")
    print(f"  skill：{skill_desc}")
    print(f"  登录态：{('已登录' if st.logged_in else '未登录') if st.logged_in is not None else '未知'}")
    if st.pending:
        print(f"  待处理任务：{st.pending}")
    print("")
    if available:
        print("结论：前置齐备，可执行小程序用例")
        return 0
    print("结论：BLOCKED")
    print(f"  原因：{reason}")
    print(f"  安装：{INSTALL}")
    print(f"  文档：{DOC_URL}")
    return 3


# --------------------------------------------------------------------- perf
def cmd_perf(args) -> int:
    from .adapters import perf
    from .demo_server import DemoServer

    cases = perf.DEMO_CASES
    if args.cases:
        path = Path(args.cases)
        if not path.is_file():
            print(f"用例文件不存在：{path}", file=sys.stderr)
            return 2
        cases = read_json(path, {"cases": []}).get("cases", [])

    if args.demo:
        with DemoServer() as server:
            results = perf.run(cases, server.base_url)
    else:
        if not args.base_url:
            print("缺少 --base-url（或用 --demo）。", file=sys.stderr)
            return 2
        results = perf.run(cases, args.base_url)

    counts: dict[str, int] = {}
    for r in results:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1

    if args.json:
        print(json.dumps(
            {"counts": counts, "results": results}, ensure_ascii=False, indent=2
        ))
    else:
        for r in results:
            print(f"  [{r['verdict']}] {r['case_id']} {r['title']} — {r['reason']}")
        print("")
        print("汇总：" + "，".join(f"{k}={v}" for k, v in counts.items()))

    if args.expect_fail:
        return 0
    return 0 if counts.get("FAIL", 0) == 0 else 1


# ----------------------------------------------------------------------- db
def cmd_db(args) -> int:
    from .adapters.db import DBAdapter
    from .demo_db import DEMO_CASES, build

    if args.demo:
        path = build()
        dsn = f"sqlite:///{path.as_posix()}"
        cases = DEMO_CASES
        banner = f"示例数据库：{path}"
    else:
        if not args.dsn:
            print("缺少 --dsn（或用 --demo）。", file=sys.stderr)
            return 2
        dsn = args.dsn
        if not args.cases:
            print("缺少 --cases（用例 JSON 文件）。", file=sys.stderr)
            return 2
        cases = read_json(Path(args.cases), {"cases": []}).get("cases", [])
        banner = f"数据库：{dsn}"

    adapter = DBAdapter(dsn)
    results = adapter.run_cases(cases)

    counts: dict[str, int] = {}
    for r in results:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1

    if args.json:
        print(json.dumps(
            {"ok": counts.get("FAIL", 0) == 0, "counts": counts, "results": results},
            ensure_ascii=False,
            indent=2,
        ))
    else:
        print(banner)
        for r in results:
            print(f"  [{r['verdict']}] {r['case_id']} {r['title']} — {r['reason']}")
        print("")
        print("汇总：" + "，".join(f"{k}={v}" for k, v in counts.items()))

    if args.expect_fail:
        return 0
    return 0 if counts.get("FAIL", 0) == 0 else 1


# --------------------------------------------------------------------- a11y
def cmd_a11y(args) -> int:
    from . import accessibility
    from .adapters.dom import Dom
    from .demo_web import A11Y_DEMO_HTML

    if args.url:
        from .adapters import a11y_browser

        result = a11y_browser.audit(args.url, wait_ms=args.wait)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(a11y_browser.render(result))
        if args.strict and result["verdict"] == "FAIL":
            return 1
        return 0

    if args.file:
        path = Path(args.file)
        if not path.is_file():
            print(f"文件不存在：{path}", file=sys.stderr)
            return 2
        dom = Dom.from_file(path)
        label = str(path)
    else:
        dom = Dom(A11Y_DEMO_HTML)
        label = "内置可访问性示例页"

    issues = accessibility.check(dom)
    if args.json:
        print(json.dumps(
            {"target": label, "count": len(issues), "issues": [i.as_dict() for i in issues]},
            ensure_ascii=False,
            indent=2,
        ))
    else:
        print(f"检查对象：{label}")
        print("")
        print(accessibility.render(issues))
        print("")
        print("说明：这是静态检查，不含真实浏览器下的 axe-core 规则（v0.6）。")
    if args.strict:
        high = [i for i in issues if i.severity == "high"]
        return 1 if high else 0
    return 0


# ------------------------------------------------------------------ predict
def cmd_predict(args) -> int:
    from .insight.predict import load_history, predict, render as render_predict
    from .store import find_project
    from .trace import load_cases

    root = find_project()
    if root is None:
        print(
            "当前目录不在 OTT 项目内：缺陷预测需要历史运行记录。"
            "先 ott init demo 并至少跑一次。",
            file=sys.stderr,
        )
        return 2
    history = load_history(root)
    items = predict(history, load_cases(root))
    if args.json:
        print(json.dumps([i.as_dict() for i in items], ensure_ascii=False, indent=2))
        return 0
    print(render_predict(items, top=args.top))
    return 0


# --------------------------------------------------------------------- logs
def cmd_logs(args) -> int:
    from .insight.logs import analyse_file, render as render_logs

    path = Path(args.file)
    if not path.is_file():
        print(f"日志文件不存在：{path}", file=sys.stderr)
        return 2
    baseline = Path(args.baseline) if args.baseline else None
    result = analyse_file(path, baseline)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(render_logs(result))
    high = [a for a in result["anomalies"] if a["severity"] == "high"]
    if args.strict and high:
        return 1
    return 0


# --------------------------------------------------------------------- data
def cmd_data(args) -> int:
    from .data_factory import FieldSpec, generate, render as render_data

    if args.spec:
        spec_path = Path(args.spec)
        if not spec_path.is_file():
            print(f"字段定义不存在：{spec_path}", file=sys.stderr)
            return 2
        raw = read_json(spec_path, {"fields": []}).get("fields", [])
    else:
        raw = [
            {"name": "email", "type": "email"},
            {"name": "phone", "type": "phone"},
            {"name": "nickname", "type": "string", "min_length": 1, "max_length": 20},
        ]

    specs = [FieldSpec.from_dict(item) for item in raw]
    result = generate(specs, count=args.count, seed=args.seed)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(render_data(result))
    if args.out:
        write_json(Path(args.out), result)
        if not args.json:
            print(f"\n已写入：{args.out}")
    return 0


# ------------------------------------------------------------------- review
def cmd_review(args) -> int:
    from .review import render as render_review
    from .review import enrich_with_ai, review_file

    path = Path(args.file)
    if not path.is_file():
        print(f"文件不存在：{path}", file=sys.stderr)
        return 2
    result = review_file(path, args.kind)
    if args.ai:
        from .llm import LLM

        text = path.read_text(encoding="utf-8", errors="replace")
        result = enrich_with_ai(result, text, LLM())
    if args.json:
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2))
    else:
        print(render_review(result))
    high = [f for f in result.findings if f.severity == "high"]
    if args.strict and high:
        return 1
    return 0


# ------------------------------------------------------------------ regress
def cmd_regress(args) -> int:
    from .insight.predict import load_history
    from .regression import load_cases as load_regression_cases
    from .regression import recommend
    from .regression import render as render_regress

    from .store import find_project

    root = find_project()
    if root is None:
        print("当前目录不在 OTT 项目内：先 ott init demo 或用 --path 指定项目。", file=sys.stderr)
        return 2
    changed = [c for c in (args.changed or []) if c]
    if not changed:
        print("缺少 --changed（逗号分隔的变更文件路径）。", file=sys.stderr)
        return 2
    plan = recommend(
        load_regression_cases(root),
        changed,
        load_history(root),
        top_risk=args.top_risk,
    )
    if args.json:
        print(json.dumps(plan.as_dict(), ensure_ascii=False, indent=2))
    else:
        print(render_regress(plan))
    return 0


# ----------------------------------------------------------------- skillopt
def cmd_skillopt(args) -> int:
    from .llm import LLM
    from .skillopt import optimize, render as render_skillopt

    llm = None if args.no_ai else LLM()
    report = optimize(args.name, llm=llm, apply=args.apply)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_skillopt(report))
    if not report.get("accepted") and report.get("reason", "").startswith("找不到"):
        return 2
    return 0


# --------------------------------------------------------------------- site
def cmd_site(args) -> int:
    from .sitegen import build

    root = Path(__file__).resolve().parents[2]
    docs_dir = root / "docs"
    if not docs_dir.is_dir():
        docs_dir = Path.cwd() / "docs"
    if not docs_dir.is_dir():
        print("找不到 docs/ 目录。", file=sys.stderr)
        return 2

    out = Path(args.out or "site").resolve()
    written = build(docs_dir, out)
    print(f"已生成 {len(written)} 个页面：{out}")
    for path in written:
        print(f"  + {path.name}")
    if args.open:
        _open(out / "index.html")
    return 0


# ------------------------------------------------------------------ unified
def cmd_compile(args) -> int:
    from . import unified

    path = Path(args.file)
    try:
        cases = unified.load(path)
    except unified.UnifiedError as exc:
        print(f"用例文件有误：{exc}", file=sys.stderr)
        return 2

    rows = unified.plan(cases, args.targets or None)
    if args.json:
        print(json.dumps(
            {
                "summary": unified.summary(rows),
                "plan": [
                    {k: v for k, v in row.items() if k != "compiled"}
                    | {"compiled": row["compiled"] is not None}
                    for row in rows
                ],
            },
            ensure_ascii=False,
            indent=2,
        ))
    else:
        print(unified.render_plan(rows))

    if args.out:
        out = Path(args.out)
        write_json(out, {
            "cases": [
                {"case_id": row["case_id"], "target": row["target"], "compiled": row["compiled"]}
                for row in rows if row["compiled"] is not None
            ]
        })
        if not args.json:
            print(f"\n已写出：{out}")
    return 0 if not unified.summary(rows)["gaps"] else 1


# -------------------------------------------------------------------- chain
def cmd_chain(args) -> int:
    from . import chain as chain_mod
    from .chain_runner import make_runner
    from .store import find_project

    path = Path(args.file)
    if not path.is_file():
        print(f"链路文件不存在：{path}", file=sys.stderr)
        return 2
    data = read_json(path, {})
    chain = data.get("chain") or (data.get("cases") or [{}])[0].get("chain")
    if not chain:
        print("链路文件中没有 chain 字段。", file=sys.stderr)
        return 2

    root = find_project()
    if root is None:
        print("当前目录不在 OTT 项目内：先 ott init demo。", file=sys.stderr)
        return 2

    api_server = None
    web_server = None
    base_url = args.base_url
    web_base = args.web_base
    dsn = args.dsn

    if args.demo:
        from .demo_server import DemoServer
        from .demo_web import WebDemoServer

        api_server = DemoServer().start()
        web_server = WebDemoServer().start()
        base_url = base_url or api_server.base_url
        web_base = web_base or web_server.base_url

    if not dsn:
        from .demo_db import build

        dsn = f"sqlite:///{build().as_posix()}"

    try:
        route = make_runner(
            base_url=base_url,
            web_base=web_base,
            dsn=dsn,
            project=Path(args.project) if args.project else None,
        )
        result = chain_mod.run(
            chain,
            route,
            context={"base_url": base_url or "", "web_base": web_base or ""},
        )
    finally:
        if api_server is not None:
            api_server.stop()
        if web_server is not None:
            web_server.stop()

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(chain_mod.render(result))

    if args.expect_fail:
        return 0
    return 0 if result["verdict"] == "PASS" else 1


# -------------------------------------------------------------------- serve
def cmd_serve(args) -> int:
    from . import server as team
    from .store import find_project

    root = find_project()
    if root is None:
        print("当前目录不在 OTT 项目内：先 ott init demo。", file=sys.stderr)
        return 2

    if not team.is_loopback(args.host) and not args.allow_remote:
        print(
            f"拒绝绑定 {args.host}：默认只监听回环地址。"
            "确需对外提供服务时加 --allow-remote，并确保前面有 TLS 反代。",
            file=sys.stderr,
        )
        return 2

    view_token = args.token or os.environ.get("ONETRUTH_VIEW_TOKEN") or ""
    write_token = args.write_token or os.environ.get("ONETRUTH_WRITE_TOKEN") or ""
    generated = False
    if not view_token and not write_token:
        view_token, write_token = team.generate_tokens()
        generated = True

    config = team.ServerConfig(
        root=root,
        host=args.host,
        port=args.port,
        view_token=view_token,
        write_token=write_token,
        store_dsn=args.dsn,
    )
    httpd = team.build_server(config)
    note = getattr(httpd, "store_note", "")

    print(f"ONE TRUTH 团队报告服务：http://{args.host}:{config.port}/")
    print(f"存储：{note}")
    print("")
    if generated:
        print("首次启动，已生成令牌（只显示这一次，请立即保存）：")
        print(f"  只读令牌 VIEW  : {view_token}")
        print(f"  上报令牌 WRITE : {write_token}")
    else:
        print("令牌：来自参数或环境变量")
    print("")
    print("用法：")
    print(f"  curl -H 'Authorization: Bearer <VIEW>' http://{args.host}:{config.port}/api/runs")
    print(f"  curl -X POST -H 'Authorization: Bearer <WRITE>' -H 'Content-Type: application/json' \\")
    print(f"       --data @.onetruth/runs/<id>/summary.json http://{args.host}:{config.port}/api/runs")
    print("")
    print("按 Ctrl+C 停止。")

    if args.open:
        _open_url(f"http://{args.host}:{config.port}/")

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        httpd.server_close()
    return 0


# --------------------------------------------------------------------- diff
def cmd_diff(args) -> int:
    from . import diff as diff_mod
    from .store import find_project

    root = find_project()
    if root is None:
        print("当前目录不在 OTT 项目内：先 ott init demo。", file=sys.stderr)
        return 2

    head = diff_mod.load_run(root, args.head)
    if head is None:
        print(f"找不到运行 {args.head or '（最近一次）'}", file=sys.stderr)
        return 2

    if args.base:
        base = diff_mod.load_run(root, args.base)
        if base is None:
            print(f"找不到运行 {args.base}", file=sys.stderr)
            return 2
    else:
        base = diff_mod.previous_run(root, head["run_id"])
        if base is None:
            print("只有一次运行，无法对比。先用 --base 指定基线运行号。", file=sys.stderr)
            return 2

    report = diff_mod.compare(base, head)
    if args.json:
        print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))
    else:
        print(diff_mod.render(report))

    if args.strict and report.regressed:
        return 1
    return 0


def cmd_app(args) -> int:
    """APP 用例静态校验：不启动模拟器、不连 Appium，也能查出配置问题。"""
    from . import unified
    from .adapters import appium

    path = Path(args.file)
    try:
        cases = unified.load(path)
    except unified.UnifiedError as exc:
        print(f"用例文件有误：{exc}", file=sys.stderr)
        return 2

    wanted = set(args.targets or ("app-android", "app-ios"))
    rows: list[dict] = []
    failures = 0
    for case in cases:
        for target in case.targets:
            if target not in wanted:
                continue
            native, missing = unified.compile_case(case, target)
            if native is None:
                problems = [missing or "编译失败"]
            else:
                problems = appium.validate_case(native, target)
            rows.append({"case_id": case.id, "title": case.title, "target": target,
                         "ok": not problems, "problems": problems})
            if problems:
                failures += 1

    env = {
        "adb": appium.adb_path(),
        "appium": shutil.which("appium"),
        "appium_server": appium._probe_server(
            os.environ.get("ONETRUTH_APPIUM_URL", appium.DEFAULT_SERVER))[0],
    }

    if args.json:
        print(json.dumps({"ok": failures == 0, "rows": rows, "env": env},
                         ensure_ascii=False, indent=2))
        return 0 if failures == 0 else 1

    print("APP 用例静态校验（不启动模拟器、不连接 Appium）")
    print("")
    if not rows:
        print("没有 APP 端用例。")
    else:
        print("| 用例 | 端 | 结果 | 问题 |")
        print("|---|---|---|---|")
        for row in rows:
            issues = "；".join(row["problems"]) if row["problems"] else "—"
            print(f"| `{row['case_id']}` | {row['target']} | "
                  f"{'OK' if row['ok'] else '**FAIL**'} | {issues} |")
    print("")
    print("环境就绪度（只读探测，不会启动任何程序）：")
    print(f"  adb：{env['adb'] or '未找到（可设 ONETRUTH_ADB_PATH）'}")
    print(f"  Appium CLI：{env['appium'] or '未安装'}")
    print(f"  Appium Server：{'可连接' if env['appium_server'] else '未运行'}")
    print("")
    if failures:
        print(f"结论：{failures} 个投影未通过静态校验")
        return 1
    print("结论：静态校验全部通过。真机/模拟器执行前仍会复查设备与驱动。")
    return 0


def cmd_run_unified(args) -> int:
    from . import unified
    from . import unified_runner
    from .store import find_project

    root = find_project()
    if root is None:
        print("当前目录不在 OTT 项目内：先 ott init demo。", file=sys.stderr)
        return 2

    path = Path(args.file)
    try:
        cases = unified.load(path)
    except unified.UnifiedError as exc:
        print(f"用例文件有误：{exc}", file=sys.stderr)
        return 2

    summary = unified_runner.run(
        cases,
        args.targets or None,
        root,
        base_url=args.base_url,
        demo=args.demo,
        project=Path(args.project) if args.project else None,
        dsn=args.dsn,
        appium_url=args.appium_url,
        appium_udid=args.udid,
        capture_trace=args.capture_trace,
    )

    counts = summary["counts"]
    print(
        f"统一执行 {summary['run_id']}："
        + "，".join(f"{k}={v}" for k, v in counts.items() if v)
        + f"；通过率 {summary['pass_rate']}（{summary['total']} 个投影）"
    )
    print("端：" + "、".join(summary["targets"]))
    md = report_mod.write_report(root, summary)
    print(f"报告：{md}")
    if args.open:
        _open(md)
    if args.expect_fail:
        return 0
    return 0 if counts.get("FAIL", 0) == 0 else 1


# ---------------------------------------------------------------- entrypoint
def build_parser() -> argparse.ArgumentParser:
    from .unified import TARGETS as UNIFIED_TARGETS

    parser = argparse.ArgumentParser(
        prog="ott",
        description="ONE TRUTH - 不接受没有证据的通过。",
    )
    parser.add_argument("--version", action="version", version=f"ott {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("doctor", help="环境体检")
    p.add_argument("--strict", action="store_true", help="有阻断项则非零退出")
    p.add_argument("--json", action="store_true", help="机器可读输出")
    p.set_defaults(func=lambda a: doctor_mod.run(a.strict, a.json))

    p = sub.add_parser("init", help="初始化项目")
    p.add_argument("name", nargs="?", default="demo", help="项目名，demo 表示生成示例")
    p.add_argument("--path", default=None)
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("ingest", help="摄取需求文档或 OpenAPI")
    p.add_argument("paths", nargs="+")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("casegen", help="生成用例草稿")
    p.add_argument("--depth", choices=("lite", "standard", "full"), default="standard")
    p.add_argument("--accept", action="store_true", help="评审确认后入库")
    p.set_defaults(func=cmd_casegen)

    p = sub.add_parser("run", help="执行用例")
    p.add_argument("--demo", action="store_true", help="启动内置示例服务")
    p.add_argument("--base-url", default=None)
    p.add_argument("--env", nargs="*", default=[], help="KEY=VALUE 注入")
    p.add_argument("--open", action="store_true", help="跑完打开报告")
    p.add_argument("--workers", type=int, default=1,
                   help="并发度（只并行读用例；写用例始终串行）")
    p.add_argument(
        "--expect-fail",
        action="store_true",
        help="用例失败也返回 0（示例/CI 用：失败是被测对象，不是构建错误）",
    )
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("report", help="从台账渲染报告")
    p.add_argument("--print", action="store_true")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("trace", help="追溯链检查")
    p.set_defaults(func=cmd_trace)

    p = sub.add_parser("do", help="用一句话驱动整条流程（AI 可选）")
    p.add_argument("goal", help="例如：跑一次冒烟并告诉我能不能上线")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--base-url", default=None)
    p.add_argument("--max-steps", type=int, default=8)
    p.add_argument("--no-ai", action="store_true", help="强制规则模式")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_do)

    p = sub.add_parser("secure", help="安全测试（必须声明授权范围）")
    p.add_argument("--target", default=None, help="被测地址，例如 http://127.0.0.1:8080")
    p.add_argument("--scope", default=None, help="授权范围文件（JSON）")
    p.add_argument("--demo", action="store_true", help="扫描内置的不安全示例服务")
    p.add_argument(
        "--fail-on",
        choices=("none", "critical", "high"),
        default="none",
        help="达到该严重度时非零退出（CI 用）",
    )
    p.set_defaults(func=cmd_secure)

    p = sub.add_parser("status", help="一屏看项目状态")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("eval", help="自检：文档/提示词/用例不变式/skill 结构")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_eval)

    p = sub.add_parser("caps", help="目标端能力矩阵")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_caps)

    p = sub.add_parser("locator", help="定位器降级链验证（离线，无需浏览器）")
    p.add_argument("--demo", action="store_true", help="用内置示例页验证")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_locator)

    p = sub.add_parser("web", help="Web 端用例执行（需要 Playwright）")
    p.add_argument("--demo", action="store_true", help="用内置示例页")
    p.set_defaults(func=cmd_run_web)

    p = sub.add_parser("h5", help="H5 端用例执行（移动视口 + 触屏）")
    p.add_argument("--demo", action="store_true", help="用内置示例页")
    p.add_argument("--device", choices=("iphone", "android", "tablet"), default="iphone")
    p.set_defaults(func=cmd_run_h5)

    p = sub.add_parser("mp", help="微信小程序运行前置检查（9420）")
    p.add_argument("--json", action="store_true")
    p.add_argument("--project", default=None, help="小程序项目目录（含 project.config.json）")
    p.set_defaults(func=cmd_mp)

    p = sub.add_parser("perf", help="性能测试（k6，可选）")
    p.add_argument("--demo", action="store_true", help="对内置示例服务压测")
    p.add_argument("--base-url", default=None)
    p.add_argument("--cases", default=None, help="性能用例 JSON")
    p.add_argument("--json", action="store_true")
    p.add_argument("--expect-fail", action="store_true")
    p.set_defaults(func=cmd_perf)

    p = sub.add_parser("db", help="数据库只读断言")
    p.add_argument("--demo", action="store_true", help="用内置示例库")
    p.add_argument("--dsn", default=None, help="sqlite:///path.db")
    p.add_argument("--cases", default=None, help="用例 JSON 文件")
    p.add_argument("--json", action="store_true")
    p.add_argument(
        "--expect-fail",
        action="store_true",
        help="断言失败也返回 0（示例/CI 用：失败是被测对象）",
    )
    p.set_defaults(func=cmd_db)

    p = sub.add_parser("a11y", help="可访问性静态检查")
    p.add_argument("--demo", action="store_true", help="用内置示例页")
    p.add_argument("--file", default=None, help="本地 HTML 文件")
    p.add_argument("--url", default=None, help="浏览器审计（真实渲染 + 对比度 + axe）")
    p.add_argument("--wait", type=int, default=500, help="页面等待毫秒")
    p.add_argument("--json", action="store_true")
    p.add_argument("--strict", action="store_true", help="有 high 级问题时非零退出")
    p.set_defaults(func=cmd_a11y)

    p = sub.add_parser("predict", help="缺陷风险预测（基于历史运行，可解释）")
    p.add_argument("--top", type=int, default=10)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_predict)

    p = sub.add_parser("logs", help="日志智能分析（模板聚类 + 异常检测）")
    p.add_argument("file")
    p.add_argument("--baseline", default=None, help="基线日志，用于对比新出现与放大")
    p.add_argument("--json", action="store_true")
    p.add_argument("--strict", action="store_true", help="有 high 级异常则非零退出")
    p.set_defaults(func=cmd_logs)

    p = sub.add_parser("data", help="测试数据构造（确定性、可复现、合成数据）")
    p.add_argument("--spec", default=None, help="字段定义 JSON")
    p.add_argument("--count", type=int, default=5)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", default=None, help="写入文件")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_data)

    p = sub.add_parser("review", help="需求 / 测试计划 / 代码 diff 结构化评审")
    p.add_argument("file")
    p.add_argument("--kind", choices=("requirement", "plan", "code"), default=None)
    p.add_argument("--json", action="store_true")
    p.add_argument("--strict", action="store_true", help="有 high 级发现则非零退出")
    p.add_argument("--ai", action="store_true", help="让模型补充评审发现（标注为待确认）")
    p.set_defaults(func=cmd_review)

    p = sub.add_parser("regress", help="智能回归范围推荐")
    p.add_argument("--changed", nargs="+", default=[], help="变更文件路径")
    p.add_argument("--top-risk", type=int, default=5)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_regress)

    p = sub.add_parser("skillopt", help="SkillOpt：轨迹驱动 + 验证门控的提示词优化")
    p.add_argument("name", help="提示词名，如 triage / casegen / agent_plan")
    p.add_argument("--apply", action="store_true", help="采纳后写入 best_skill.md")
    p.add_argument("--no-ai", action="store_true", help="只评估，不生成候选")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_skillopt)

    p = sub.add_parser("site", help="生成静态文档站点（零依赖）")
    p.add_argument("--out", default="site", help="输出目录")
    p.add_argument("--open", action="store_true", help="生成后打开首页")
    p.set_defaults(func=cmd_site)

    p = sub.add_parser("compile", help="把统一用例编译成各端原生用例")
    p.add_argument("file", help="统一用例文件（JSON/YAML）")
    p.add_argument("--targets", nargs="*", default=None, choices=UNIFIED_TARGETS)
    p.add_argument("--out", default=None, help="输出编译结果 JSON")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_compile)

    p = sub.add_parser("run-unified", help="一份用例跨端执行，合并成一份台账")
    p.add_argument("file", help="统一用例文件（JSON/YAML）")
    p.add_argument("--targets", nargs="*", default=None, choices=UNIFIED_TARGETS)
    p.add_argument("--demo", action="store_true", help="用内置示例服务")
    p.add_argument("--base-url", default=None)
    p.add_argument("--project", default=None, help="小程序项目路径")
    p.add_argument("--dsn", default=None, help="数据库 DSN（缺省用内置示例库）")
    p.add_argument("--appium-url", default=None, help="Appium Server URL（默认 http://127.0.0.1:4723）")
    p.add_argument("--udid", default=None, help="选定的 Android device serial / iOS Simulator UDID")
    p.add_argument("--capture-trace", action="store_true",
                   help="为 Web/H5 保存 Playwright Trace（会包含页面快照；Trace 默认关闭）")
    p.add_argument("--open", action="store_true")
    p.add_argument("--expect-fail", action="store_true")
    p.set_defaults(func=cmd_run_unified)

    p = sub.add_parser("chain", help="跨端串联：一步的结果喂给下一步")
    p.add_argument("file", help="链路文件（JSON）")
    p.add_argument("--demo", action="store_true", help="用内置 API + 页面示例服务")
    p.add_argument("--base-url", default=None, help="API 服务地址")
    p.add_argument("--web-base", default=None, help="页面服务地址")
    p.add_argument("--dsn", default=None)
    p.add_argument("--project", default=None, help="小程序项目路径")
    p.add_argument("--json", action="store_true")
    p.add_argument("--expect-fail", action="store_true")
    p.set_defaults(func=cmd_chain)

    p = sub.add_parser("serve", help="团队报告服务（令牌权限 + 审计日志）")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8787)
    p.add_argument("--token", default=None, help="只读令牌")
    p.add_argument("--write-token", default=None, help="上报令牌")
    p.add_argument("--dsn", default=None, help="postgres://…（可选，缺 psycopg 回退文件存储）")
    p.add_argument("--allow-remote", action="store_true", help="允许绑定非回环地址")
    p.add_argument("--open", action="store_true")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("diff", help="对比两次运行：修了什么、坏了什么")
    p.add_argument("--base", default=None, help="基线运行号（默认上一次）")
    p.add_argument("--head", default=None, help="目标运行号（默认最近一次）")
    p.add_argument("--json", action="store_true")
    p.add_argument("--strict", action="store_true", help="有回归则非零退出（CI 用）")
    p.set_defaults(func=cmd_diff)

    p = sub.add_parser("app", help="APP 用例静态校验（不启动模拟器）")
    p.add_argument("file", help="统一用例文件（JSON/YAML）")
    p.add_argument("--targets", nargs="*", default=None,
                   choices=("app-android", "app-ios"))
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_app)

    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except SystemExit as exc:
        return int(exc.code or 0)


if __name__ == "__main__":
    raise SystemExit(main())
