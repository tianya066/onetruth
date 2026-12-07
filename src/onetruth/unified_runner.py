"""Execute a unified plan across adapters and merge into one ledger."""

from __future__ import annotations

import time
import os
from pathlib import Path

from . import report as report_mod
from .adapters.db import DBAdapter
from .adapters.h5 import H5Adapter
from .adapters.miniprogram import MiniprogramAdapter
from .adapters import perf as perf_adapter
from .adapters.web import WebAdapter
from .runner import execute as execute_http
from .store import ensure_dir, meta_dir, new_run_id, write_json
from .unified import TARGETS, compile_case, load, plan, summary as plan_summary


def _not_run(case_id: str, title: str, target: str, reason: str) -> dict:
    return {
        "case_id": case_id,
        "title": title,
        "target": target,
        "verdict": "NOT_RUN",
        "reason": reason,
        "evidence": [],
    }


def run(
    cases,
    targets: list[str] | None,
    root: Path,
    *,
    base_url: str | None = None,
    demo: bool = False,
    project: Path | None = None,
    dsn: str | None = None,
    mp_demo: bool = False,
    appium_url: str | None = None,
    appium_udid: str | None = None,
    capture_trace: bool = False,
) -> dict:
    rows = plan(cases, targets)
    stats = plan_summary(rows)

    grouped: dict[str, list[dict]] = {}
    for row in rows:
        grouped.setdefault(row["target"], []).append(row)

    run_id = new_run_id()
    run_dir = ensure_dir(meta_dir(root) / "runs" / run_id)
    results: list[dict] = []

    demo_server = None
    web_demo = None
    demo_db_path = None
    if demo:
        from .demo_server import DemoServer
        from .demo_web import WebDemoServer

        demo_server = DemoServer().start()
        # API and page targets need different fixtures: a JSON API cannot serve
        # an HTML page, and pretending otherwise produces false failures.
        if any(t in grouped for t in ("web", "h5")):
            web_demo = WebDemoServer().start()
        base_url = base_url or demo_server.base_url

    try:
        for target in TARGETS:
            target_rows = grouped.get(target)
            if not target_rows:
                continue

            runnable = []
            for row in target_rows:
                if row["compiled"] is None:
                    results.append(
                        _not_run(row["case_id"], row["title"], target, row["missing"] or "未提供绑定")
                    )
                else:
                    runnable.append(row["compiled"])
            if not runnable:
                continue

            if target == "api":
                if not base_url:
                    results.extend(
                        _not_run(c["id"], c["title"], "api", "缺少 base_url") for c in runnable
                    )
                    continue
                results.extend(execute_http(runnable, base_url, run_dir))

            elif target in ("web", "h5"):
                adapter = WebAdapter() if target == "web" else H5Adapter()
                target_url = (web_demo.base_url if web_demo else base_url)
                if not target_url:
                    results.extend(
                        _not_run(c["id"], c["title"], target, "缺少 base_url") for c in runnable
                    )
                    continue
                results.extend(adapter.run_cases(
                    runnable, target_url, evidence_dir=run_dir,
                    capture_trace=capture_trace or any(c.get("capture_trace") for c in runnable),
                ))

            elif target == "db":
                if dsn:
                    db_dsn = dsn
                else:
                    from .demo_db import build

                    demo_db_path = demo_db_path or build()
                    db_dsn = f"sqlite:///{Path(demo_db_path).as_posix()}"
                results.extend(DBAdapter(db_dsn).run_cases(runnable))

            elif target == "mp-wechat":
                results.extend(MiniprogramAdapter(project).run_cases(runnable))

            elif target in ("app-android", "app-ios"):
                from .adapters.appium import AppiumAdapter

                platform_name = "Android" if target == "app-android" else "iOS"
                app_adapter = AppiumAdapter(
                    platform_name,
                    server_url=(appium_url or os.environ.get(
                        "ONETRUTH_APPIUM_URL", "http://127.0.0.1:4723")),
                    udid=(appium_udid or os.environ.get("ONETRUTH_APPIUM_UDID")),
                )
                results.extend(app_adapter.run_cases(runnable, evidence_dir=run_dir))

            elif target == "perf":
                if not base_url:
                    results.extend(
                        _not_run(c["id"], c["title"], "perf", "缺少 base_url") for c in runnable
                    )
                    continue
                results.extend(perf_adapter.run(runnable, base_url))

    finally:
        if demo_server is not None:
            demo_server.stop()
        if web_demo is not None:
            web_demo.stop()

    states = ("PASS", "FAIL", "BLOCKED", "NOT_RUN", "OBSERVATION", "NON_DEFECT", "KNOWN_GAP")
    counts = {state: 0 for state in states}
    for result in results:
        counts[result["verdict"]] = counts.get(result["verdict"], 0) + 1

    judged = counts["PASS"] + counts["FAIL"] + counts["OBSERVATION"]
    pass_rate = f"{counts['PASS'] * 100 / judged:.1f}%" if judged else "N/A"

    summary = {
        "run_id": run_id,
        "kind": "unified",
        "base_url": base_url,
        "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "plan": stats,
        "targets": sorted(grouped),
        "total": len(results),
        "counts": counts,
        "pass_rate": pass_rate,
        "results": results,
    }
    write_json(run_dir / "summary.json", summary)
    return summary
