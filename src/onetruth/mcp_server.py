"""MCP server (stdio) exposing ONE TRUTH to any AI client.

Protocol: JSON-RPC 2.0 over stdio. Logs go to stderr only; stdout carries frames.
Start with:  ott-mcp        (or: python -m onetruth.mcp_server)
"""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

from . import __version__
from . import doctor as doctor_mod
from .agent import Agent
from .casegen import template
from .ingest import docs as docs_mod
from .ingest import openapi as openapi_mod
from .llm import LLM
from .report import write_report
from .runner import latest_run, run as run_cases
from .store import find_project, read_json, write_json
from .trace import check as trace_check
from .trace import load_cases

TOOL_SCHEMA = {"type": "object", "properties": {}, "additionalProperties": False}


def _schema(**props) -> dict:
    return {"type": "object", "properties": props, "additionalProperties": False}


TOOLS = [
    {
        "name": "ott_doctor",
        "description": "检查本机测试环境：哪些可用、哪些降级、哪些阻断，以及影响哪些端。",
        "inputSchema": TOOL_SCHEMA,
    },
    {
        "name": "ott_ingest",
        "description": "摄取需求文档（md/txt/docx）或 OpenAPI（json/yaml），抽成可追溯的需求点。",
        "inputSchema": _schema(
            path={"type": "string", "description": "文件绝对路径"},
        ),
    },
    {
        "name": "ott_casegen",
        "description": "根据已摄取的需求点生成用例草稿并入库（草稿需人工确认）。",
        "inputSchema": _schema(
            depth={"type": "string", "enum": ["lite", "standard", "full"]},
        ),
    },
    {
        "name": "ott_run",
        "description": "执行用例，产出七态结果与证据。demo=true 时用内置示例服务。",
        "inputSchema": _schema(
            demo={"type": "boolean"},
            base_url={"type": "string", "description": "被测服务地址"},
        ),
    },
    {
        "name": "ott_triage",
        "description": "对最近一次运行的失败给出根因候选（含证据引用），不下判定。",
        "inputSchema": TOOL_SCHEMA,
    },
    {
        "name": "ott_report",
        "description": "从台账渲染 Markdown 报告。",
        "inputSchema": TOOL_SCHEMA,
    },
    {
        "name": "ott_trace",
        "description": "断链检查：无来源的用例、无证据的 PASS、无对应结果的用例。",
        "inputSchema": TOOL_SCHEMA,
    },
    {
        "name": "ott_do",
        "description": "用一句话驱动整条流程（摄取→生成→执行→归因→报告）。",
        "inputSchema": _schema(
            goal={"type": "string", "description": "例如：跑一次冒烟并给出结论"},
            demo={"type": "boolean"},
            base_url={"type": "string"},
        ),
    },
    {
        "name": "ott_secure",
        "description": (
            "非破坏性安全测试：响应头、CORS、未鉴权访问、无效令牌、IDOR、错误泄露、"
            "Cookie 属性、危险方法、反射型注入、限流。必须提供 scope（授权范围）或 demo=true。"
        ),
        "inputSchema": _schema(
            target={"type": "string", "description": "被测地址"},
            scope={"type": "string", "description": "授权范围 JSON 路径"},
            demo={"type": "boolean", "description": "扫描内置不安全示例服务"},
        ),
    },
]


def _root() -> Path:
    root = find_project()
    if root is None:
        raise RuntimeError("当前目录不在 OTT 项目内，请先在项目根目录运行 ott init")
    return root


def _tool_doctor(_args: dict) -> str:
    checks = doctor_mod.collect()
    return doctor_mod.render(checks)


def _tool_ingest(args: dict) -> str:
    root = _root()
    path = Path(args.get("path") or "")
    if not path.is_file():
        raise RuntimeError(f"文件不存在：{path}")
    agent = Agent(root, llm=LLM())
    if path.suffix.lower() in (".json", ".yaml", ".yml"):
        contract = openapi_mod.read_contract(path)
        write_json(root / ".onetruth" / "parsed" / contract["source_id"] / "endpoints.json", contract)
        points = openapi_mod.extract_points(contract)
    else:
        doc = docs_mod.read_document(path)
        write_json(root / ".onetruth" / "parsed" / doc["source_id"] / "source.json", doc)
        points = docs_mod.extract_points(doc)
    store_path = root / ".onetruth" / "points" / "points.json"
    existing = read_json(store_path, {"points": []})
    known = {p["id"] for p in existing["points"]}
    existing["points"].extend([p for p in points if p["id"] not in known])
    write_json(store_path, existing)
    del agent
    return f"摄取 {path.name}，新增 {len(points)} 个需求点；累计 {len(existing['points'])} 个。"


def _tool_casegen(args: dict) -> str:
    root = _root()
    points = read_json(root / ".onetruth" / "points" / "points.json", {"points": []})["points"]
    if not points:
        raise RuntimeError("没有需求点，先调用 ott_ingest")
    endpoints: list[dict] = []
    for parsed in (root / ".onetruth" / "parsed").glob("*/endpoints.json"):
        endpoints.extend(read_json(parsed, {"endpoints": []}).get("endpoints", []))
    draft = template.generate(points, endpoints, args.get("depth") or "standard")
    write_json(root / ".onetruth" / "cases" / "draft.json", draft)
    write_json(root / ".onetruth" / "cases" / "cases.json", {"cases": draft["cases"]})
    return (
        f"生成 {len(draft['cases'])} 条用例入库；"
        f"待确认项 {len(draft['open_questions'])} 个（草稿，需人工确认）。"
    )


def _tool_run(args: dict) -> str:
    root = _root()
    cases = load_cases(root)
    if not cases:
        raise RuntimeError("用例库为空")
    if args.get("demo"):
        from .demo_server import DemoServer

        with DemoServer() as server:
            summary = run_cases(cases, server.base_url, root)
    else:
        base_url = args.get("base_url")
        if not base_url:
            raise RuntimeError("缺少 base_url")
        summary = run_cases(cases, base_url, root)
    counts = summary["counts"]
    detail = "，".join(f"{k}={v}" for k, v in counts.items() if v)
    return f"运行 {summary['run_id']}：{detail}；通过率 {summary['pass_rate']}"


def _tool_triage(_args: dict) -> str:
    root = _root()
    agent = Agent(root, llm=LLM())
    ok, text, _ = agent._triage()  # noqa: SLF001 - intentional reuse of the journaled path
    if not ok:
        raise RuntimeError(text)
    return text


def _tool_report(_args: dict) -> str:
    root = _root()
    summary = latest_run(root)
    if not summary:
        raise RuntimeError("没有运行记录")
    md = write_report(root, summary)
    return f"报告：{md}"


def _tool_trace(_args: dict) -> str:
    root = _root()
    problems = trace_check(root, latest_run(root), load_cases(root))
    if problems:
        raise RuntimeError("断链 " + str(len(problems)) + " 处：" + "；".join(problems[:5]))
    return "追溯链完整，无孤儿。"


def _tool_do(args: dict) -> str:
    root = _root()
    agent = Agent(root, llm=LLM())
    run = agent.do(
        args.get("goal") or "跑一次完整流程并给出结论",
        demo=bool(args.get("demo")),
        base_url=args.get("base_url"),
    )
    lines = [f"目标：{run.goal}"]
    for step in run.steps:
        lines.append(f"[{step.n}] {step.action} · {step.result}")
    lines.append(f"结论：{run.summary}")
    if run.next_hint:
        lines.append(f"下一步：{run.next_hint}")
    return "\n".join(lines)


def _tool_secure(args: dict) -> str:
    from .security import demo_server as sec_demo
    from .security import scanner
    from .security.scope import ScopeError, load_scope

    root = _root()
    try:
        if args.get("demo"):
            with sec_demo.InsecureDjangoServer() as server:
                summary = scanner.scan(server.base_url, scanner.demo_scope(server.base_url), root)
        else:
            target = args.get("target")
            if not target:
                raise RuntimeError("缺少 target")
            summary = scanner.scan(target, load_scope(args.get("scope")), root)
    except ScopeError as exc:
        raise RuntimeError(f"拒绝执行：{exc}") from exc

    md = scanner.write_report(root, summary)
    sev = "，".join(f"{k}={v}" for k, v in summary["severity_counts"].items() if v)
    top = sorted(summary["findings"], key=lambda f: f["severity"])[:5]
    lines = [f"安全扫描完成：{sev}；共 {summary['total']} 项", f"报告：{md}"]
    for f in top:
        lines.append(f"[{f['severity']}] {f['id']} {f['title']} — {f['state']}")
    return "\n".join(lines)


HANDLERS = {
    "ott_doctor": _tool_doctor,
    "ott_ingest": _tool_ingest,
    "ott_casegen": _tool_casegen,
    "ott_run": _tool_run,
    "ott_triage": _tool_triage,
    "ott_report": _tool_report,
    "ott_trace": _tool_trace,
    "ott_do": _tool_do,
    "ott_secure": _tool_secure,
}


def _send(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _error(id_, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}


def handle(request: dict) -> dict | None:
    method = request.get("method")
    rid = request.get("id")

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "onetruth", "version": __version__},
            },
        }
    if method in ("notifications/initialized", "initialized"):
        return None
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = request.get("params") or {}
        name = params.get("name")
        handler = HANDLERS.get(name)
        if handler is None:
            return _error(rid, -32601, f"unknown tool: {name}")
        try:
            text = handler(params.get("arguments") or {})
        except Exception as exc:  # noqa: BLE001
            print(traceback.format_exc(), file=sys.stderr)
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {"isError": True, "content": [{"type": "text", "text": str(exc)}]},
            }
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"isError": False, "content": [{"type": "text", "text": text}]},
        }
    return _error(rid, -32601, f"unknown method: {method}")


def main() -> int:
    print("onetruth MCP server ready (stdio)", file=sys.stderr)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError as exc:
            _send(_error(None, -32700, f"parse error: {exc}"))
            continue
        response = handle(request)
        if response is not None:
            _send(response)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
