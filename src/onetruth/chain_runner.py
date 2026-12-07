"""Execute a cross-target chain by routing each step to its adapter."""

from __future__ import annotations

import tempfile
from pathlib import Path

from .adapters.db import DBAdapter
from .adapters.h5 import H5Adapter
from .adapters.miniprogram import MiniprogramAdapter
from .adapters.web import WebAdapter
from .runner import execute as execute_http


def _as_case(step: dict, index: int) -> dict:
    return {
        "id": f"CHAIN-{index:02d}",
        "title": step.get("title") or step.get("target", ""),
        "target": step.get("target"),
        "write": bool(step.get("write")),
        "readback": step.get("readback"),
        "steps": step.get("steps") or [],
    }


def make_runner(*, base_url: str | None, web_base: str | None = None,
                dsn: str | None = None, project: Path | None = None):
    """Build the router used by chain.run()."""

    def route(step: dict, variables: dict):
        target = step.get("target")
        title = step.get("title") or target

        if target == "api":
            if not base_url:
                return "BLOCKED", "缺少 base_url", None, []
            case = _as_case(step, 1)
            with tempfile.TemporaryDirectory() as tmp:
                result = execute_http([case], base_url, Path(tmp))[0]
            payload = _last_response(result)
            return result["verdict"], result.get("reason", ""), payload, [
                {"kind": "http", "steps": result.get("steps", [])}
            ]

        if target in ("web", "h5"):
            url = web_base or base_url
            if not url:
                return "BLOCKED", "缺少页面服务地址", None, []
            adapter = WebAdapter() if target == "web" else H5Adapter()
            case = _as_case(step, 1)
            outcome = adapter.run_cases([case], url)[0]
            return outcome["verdict"], outcome.get("reason", ""), {"url": url}, outcome.get("evidence", [])

        if target == "db":
            if not dsn:
                return "BLOCKED", "缺少数据库 DSN", None, []
            case = {
                "id": "CHAIN-DB",
                "title": title,
                "target": "db",
                "checks": step.get("checks") or [],
            }
            outcome = DBAdapter(dsn).run_cases([case])[0]
            return outcome["verdict"], outcome.get("reason", ""), None, outcome.get("evidence", [])

        if target == "mp-wechat":
            if not project:
                return "BLOCKED", "缺少小程序项目路径", None, []
            case = {
                "id": "CHAIN-MP",
                "title": title,
                "target": "mp-wechat",
                "steps": step.get("steps") or [],
            }
            outcome = MiniprogramAdapter(project).run_cases([case])[0]
            return outcome["verdict"], outcome.get("reason", ""), None, outcome.get("evidence", [])

        return "BLOCKED", f"链路暂不支持端 {target}", None, []

    return route


def _last_response(result: dict):
    for entry in reversed(result.get("steps") or []):
        response = entry.get("response") or {}
        if "json" in response:
            return response["json"]
    return None
