"""Ingest API contracts: OpenAPI 2/3 in JSON (YAML needs PyYAML)."""

from __future__ import annotations

import json
from pathlib import Path

from ..store import sha256_file

METHODS = ("get", "post", "put", "patch", "delete")


def _load(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() in (".yaml", ".yml"):
        try:
            import yaml  # type: ignore
        except ImportError as exc:  # pragma: no cover
            raise SystemExit(
                "读取 YAML 需要 PyYAML：pip install pyyaml；或先转成 JSON。"
            ) from exc
        return yaml.safe_load(text)
    return json.loads(text)


def read_contract(path: Path) -> dict:
    path = Path(path).resolve()
    if not path.is_file():
        raise SystemExit(f"文件不存在: {path}")
    spec = _load(path)
    source_id = f"api-{sha256_file(path)[:8]}"
    version = (spec.get("info") or {}).get("version") or "unknown"

    endpoints: list[dict] = []
    for route, item in (spec.get("paths") or {}).items():
        if not isinstance(item, dict):
            continue
        for method in METHODS:
            op = item.get(method)
            if not isinstance(op, dict):
                continue
            required_fields = _required_fields(op)
            endpoints.append(
                {
                    "id": f"API-{len(endpoints) + 1:02d}",
                    "method": method.upper(),
                    "path": route,
                    "operation_id": op.get("operationId") or "",
                    "summary": op.get("summary") or "",
                    "required_fields": required_fields,
                    "responses": sorted((op.get("responses") or {}).keys()),
                    "write": method in ("post", "put", "patch", "delete"),
                }
            )
    return {
        "source_id": source_id,
        "kind": "openapi",
        "path": str(path),
        "sha256": sha256_file(path),
        "version": version,
        "title": (spec.get("info") or {}).get("title") or "",
        "endpoints": endpoints,
    }


def _required_fields(op: dict) -> list[str]:
    fields: list[str] = []
    body = op.get("requestBody") or {}
    for media in (body.get("content") or {}).values():
        schema = (media or {}).get("schema") or {}
        fields.extend(schema.get("required") or [])
    for param in op.get("parameters") or []:
        if isinstance(param, dict) and param.get("required"):
            fields.append(param.get("name") or "")
    return [f for f in dict.fromkeys(fields) if f]


def extract_points(contract: dict) -> list[dict]:
    points: list[dict] = []
    for ep in contract["endpoints"]:
        points.append(
            {
                "id": f"{ep['id']}-HAPPY",
                "title": f"{ep['method']} {ep['path']} 正常路径",
                "type": "functional",
                "source_id": contract["source_id"],
                "anchor": {"source": contract["source_id"], "section": ep["method"], "line": 0},
                "quote": ep.get("summary") or ep["path"],
            }
        )
        if ep["required_fields"]:
            points.append(
                {
                    "id": f"{ep['id']}-REQ",
                    "title": f"{ep['method']} {ep['path']} 缺失必填应拒绝",
                    "type": "exception",
                    "source_id": contract["source_id"],
                    "anchor": {"source": contract["source_id"], "section": ep["method"], "line": 0},
                    "quote": "required: " + ", ".join(ep["required_fields"]),
                }
            )
    return points
