"""各目标端执行：Web/H5/小程序/性能/数据库/无障碍/APP/跨端统一。

由 cli.py 拆分而来，行为与拆分前一致。
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

from .. import report as report_mod
from ..demo import DEMO_CASES, DEMO_OPENAPI, DEMO_REQUIREMENT
from ..runner import latest_run, run as run_cases
from ..store import read_json

from .common import _open


def cmd_run_web(args) -> int:
    from ..adapters.web import WebAdapter
    from ..demo_web import LOCATOR_DEMO, WebDemoServer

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

def cmd_run_h5(args) -> int:
    from ..adapters.h5 import H5Adapter
    from ..demo_web import LOCATOR_DEMO, WebDemoServer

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

def cmd_mp(args) -> int:
    from ..adapters.miniprogram import DOC_URL, INSTALL, MiniprogramAdapter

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

def cmd_perf(args) -> int:
    from ..adapters import perf
    from ..demo_server import DemoServer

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

def cmd_db(args) -> int:
    from ..adapters.db import DBAdapter
    from ..demo_db import DEMO_CASES, build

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

def cmd_a11y(args) -> int:
    from .. import accessibility
    from ..adapters.dom import Dom
    from ..demo_web import A11Y_DEMO_HTML

    if args.url:
        from ..adapters import a11y_browser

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

def cmd_app(args) -> int:
    """APP 用例静态校验：不启动模拟器、不连 Appium，也能查出配置问题。"""
    from .. import unified
    from ..adapters import appium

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
    from .. import unified
    from .. import unified_runner
    from ..store import find_project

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
