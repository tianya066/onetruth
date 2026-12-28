"""质量与治理：安全、状态、自检、能力矩阵、定位器。

由 cli.py 拆分而来，行为与拆分前一致。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from ..store import project_root


def cmd_secure(args) -> int:
    from ..security import demo_server as sec_demo
    from ..security import scanner
    from ..security.scope import ScopeError, load_scope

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

def cmd_status(args) -> int:
    from .. import status as status_mod
    from ..store import find_project

    root = find_project()
    if root is None:
        print("当前目录不在 OTT 项目内。先执行 ott init demo。", file=sys.stderr)
        return 2
    state = status_mod.gather(root)
    print(status_mod.as_json(state) if args.json else status_mod.render(state))
    return 0

def cmd_eval(args) -> int:
    import json as _json

    from .. import evaluate
    from ..store import find_project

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

def cmd_caps(args) -> int:
    from ..adapters import base as adapter_base

    caps = adapter_base.capabilities()
    if args.json:
        print(
            json.dumps([c.as_dict() for c in caps], ensure_ascii=False, indent=2)
        )
        return 0
    print(adapter_base.render_matrix(caps))
    return 0

def cmd_locator(args) -> int:
    from ..adapters.dom import Dom
    from ..demo_web import DEMO_HTML, LOCATOR_DEMO
    from ..locators import Locator
    from ..locators import resolve as resolve_locator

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
