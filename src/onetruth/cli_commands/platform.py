"""平台能力：文档站、编译、跨端串联、团队服务、运行对比。

由 cli.py 拆分而来，行为与拆分前一致。
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from ..store import read_json, write_json

from .common import _open, _open_url


def cmd_site(args) -> int:
    from ..sitegen import build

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

def cmd_compile(args) -> int:
    from .. import unified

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

def cmd_chain(args) -> int:
    from .. import chain as chain_mod
    from ..chain_runner import make_runner
    from ..store import find_project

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
        from ..demo_server import DemoServer
        from ..demo_web import WebDemoServer

        api_server = DemoServer().start()
        web_server = WebDemoServer().start()
        base_url = base_url or api_server.base_url
        web_base = web_base or web_server.base_url

    if not dsn:
        from ..demo_db import build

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

def cmd_serve(args) -> int:
    from .. import server as team
    from ..store import find_project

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

def cmd_diff(args) -> int:
    from .. import diff as diff_mod
    from ..store import find_project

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
