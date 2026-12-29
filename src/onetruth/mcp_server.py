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
from .runner import latest_run
from .runner import run as run_cases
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
    ok, text, _ = agent._triage()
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

RESOURCES = [
    {
        "uri": "ott://status",
        "name": "项目状态",
        "description": "来源数、用例数、最近运行与安全扫描、追溯链状态",
        "mimeType": "application/json",
    },
    {
        "uri": "ott://report/latest",
        "name": "最新测试报告",
        "description": "最近一次运行的七态报告（Markdown）",
        "mimeType": "text/markdown",
    },
    {
        "uri": "ott://security/latest",
        "name": "最新安全报告",
        "description": "最近一次安全扫描结果（Markdown）",
        "mimeType": "text/markdown",
    },
]

PROMPTS = [
    {
        "name": "ott_smoke",
        "description": "跑一次冒烟并按七态解释结果，不合并状态、不宣称全部通过",
        "arguments": [],
    },
    {
        "name": "ott_casegen_review",
        "description": "评审用例草稿：断言可观察性、写操作回读与清理、阻塞型待确认项",
        "arguments": [
            {"name": "draft_path", "description": "草稿文件路径", "required": True},
        ],
    },
    {
        "name": "ott_triage_failure",
        "description": "基于证据给根因候选与下一步，不输出判定",
        "arguments": [
            {"name": "run_id", "description": "运行号，留空表示最近一次", "required": False},
        ],
    },
]


def _read_resource(uri: str) -> dict:
    from .report import render as render_report
    from .security.scanner import render as render_security
    from .status import as_json as status_json
    from .status import gather

    root = _root()
    if uri == "ott://status":
        return {"uri": uri, "mimeType": "application/json", "text": status_json(gather(root))}
    if uri == "ott://report/latest":
        summary = latest_run(root)
        if not summary:
            raise RuntimeError("还没有运行记录，先执行 ott_run")
        return {"uri": uri, "mimeType": "text/markdown", "text": render_report(summary)}
    if uri == "ott://security/latest":
        runs = sorted((root / ".onetruth" / "runs").glob("*/security.json"))
        if not runs:
            raise RuntimeError("还没有安全扫描记录，先执行 ott_secure")
        data = json.loads(runs[-1].read_text(encoding="utf-8"))
        return {"uri": uri, "mimeType": "text/markdown", "text": render_security(data)}
    raise RuntimeError(f"未知资源：{uri}")


def _prompt_text(name: str, args: dict) -> dict:
    if name == "ott_smoke":
        body = (
            "请运行 `ott status` 与 `ott run`（或 `ott run --demo`），然后：\n"
            "1) 用七态列出结果，不要合并状态；\n"
            "2) 对每条 FAIL 指出期望与实际；\n"
            "3) 说明 BLOCKED / NOT_RUN 的具体原因；\n"
            "4) 不要使用「全部通过」「验证完成」这类表述。"
        )
    elif name == "ott_casegen_review":
        path = args.get("draft_path") or ".onetruth/cases/draft.json"
        body = (
            f"阅读 {path}，逐条评审：\n"
            "1) 断言是否为可观察事实（业务码/状态/回读），否则标出；\n"
            "2) write=true 的用例是否有 readback 与 cleanup，没有的列出来；\n"
            "3) open_questions 里 blocking=true 的必须先问人；\n"
            "4) 不要替作者补业务规则。"
        )
    elif name == "ott_triage_failure":
        run_id = args.get("run_id") or "最近一次"
        body = (
            f"对 {run_id} 的失败执行 `ott triage`，然后：\n"
            "1) 按 product_defect / env_issue / data_issue / test_defect / flaky / unknown 分类；\n"
            "2) 每条给证据引用，没有证据的猜测不要写；\n"
            "3) 不要输出 PASS/FAIL 结论。"
        )
    else:
        raise RuntimeError(f"未知 prompt：{name}")

    description = next((p["description"] for p in PROMPTS if p["name"] == name), "")
    return {
        "description": description,
        "messages": [{"role": "user", "content": {"type": "text", "text": body}}],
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
                "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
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
        except Exception as exc:  # noqa: BLE001 - 单个请求失败返回错误帧，不拖垮 MCP 服务
            print(traceback.format_exc(), file=sys.stderr)
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {"isError": True, "content": [{"type": "text", "text": str(exc)}]},
            }
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "isError": False,
                "content": [{"type": "text", "text": text}],
                "structuredContent": {"ok": True, "tool": name, "text": text},
            },
        }
    if method == "resources/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"resources": RESOURCES}}
    if method == "resources/read":
        uri = (request.get("params") or {}).get("uri")
        try:
            contents = _read_resource(uri)
        except Exception as exc:  # noqa: BLE001 - 单个请求失败返回错误帧，不拖垮 MCP 服务
            return _error(rid, -32002, str(exc))
        return {"jsonrpc": "2.0", "id": rid, "result": {"contents": [contents]}}
    if method == "prompts/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"prompts": PROMPTS}}
    if method == "prompts/get":
        params = request.get("params") or {}
        try:
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": _prompt_text(params.get("name"), params.get("arguments") or {}),
            }
        except Exception as exc:  # noqa: BLE001 - 单个请求失败返回错误帧，不拖垮 MCP 服务
            return _error(rid, -32602, str(exc))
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
