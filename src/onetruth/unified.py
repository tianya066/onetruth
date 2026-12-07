"""Unified case model: one source, compiled per target.

A unified case declares what to verify (title, assertions, source anchor) and a
`bindings` map describing how each target performs it. Compiling produces the
native shape each adapter already understands, so the adapters stay unchanged.

Design rules:
  * a target listed but without a binding is NOT silently skipped - it becomes
    NOT_RUN with an explicit reason;
  * compilation never invents steps; it only copies and validates;
  * every compiled case keeps `source_point`, so the trace chain survives the
    cross-target hop.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

TARGETS = ("api", "web", "h5", "app-android", "app-ios", "db", "mp-wechat", "perf")
KINDS = {"api": "http", "web": "page", "h5": "page", "app-android": "native-app",
         "app-ios": "native-app", "db": "sql", "mp-wechat": "tool", "perf": "load"}


class UnifiedError(ValueError):
    """A case file that cannot be trusted."""


@dataclass
class UnifiedCase:
    id: str
    title: str
    source_point: str | None
    targets: list[str]
    bindings: dict
    priority: str = "P1"
    type: str = "functional"
    write: bool = False
    readback: str | None = None

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "source_point": self.source_point,
            "targets": self.targets,
            "bindings": self.bindings,
            "priority": self.priority,
            "type": self.type,
            "write": self.write,
            "readback": self.readback,
        }


def load(path: Path) -> list[UnifiedCase]:
    path = Path(path)
    if not path.is_file():
        raise UnifiedError(f"文件不存在：{path}")
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() in (".yaml", ".yml"):
        try:
            import yaml  # type: ignore
        except ImportError as exc:
            raise UnifiedError(
                "读取 YAML 需要 PyYAML：pip install pyyaml；或改用 JSON。"
            ) from exc
        data = yaml.safe_load(text)
    else:
        data = json.loads(text)

    raw_cases = data.get("cases") if isinstance(data, dict) else data
    if not isinstance(raw_cases, list):
        raise UnifiedError("用例文件必须是 {\"cases\": [...]} 或数组")

    cases: list[UnifiedCase] = []
    seen: set[str] = set()
    for index, item in enumerate(raw_cases, start=1):
        if not isinstance(item, dict):
            raise UnifiedError(f"第 {index} 条不是对象")
        cid = item.get("id")
        if not cid:
            raise UnifiedError(f"第 {index} 条缺少 id")
        if cid in seen:
            raise UnifiedError(f"重复的用例 id：{cid}")
        seen.add(cid)

        bindings = item.get("bindings") or {}
        if not isinstance(bindings, dict) or not bindings:
            raise UnifiedError(f"{cid} 缺少 bindings（至少一个端）")
        unknown = [t for t in bindings if t not in TARGETS]
        if unknown:
            raise UnifiedError(f"{cid} 有未知端：{', '.join(unknown)}；允许：{', '.join(TARGETS)}")

        declared = item.get("targets")
        targets = [t for t in (declared or list(bindings)) if t in TARGETS]
        if not targets:
            raise UnifiedError(f"{cid} 没有有效 targets")

        cases.append(
            UnifiedCase(
                id=cid,
                title=item.get("title") or cid,
                source_point=item.get("source_point"),
                targets=targets,
                bindings=bindings,
                priority=item.get("priority") or "P1",
                type=item.get("type") or "functional",
                write=bool(item.get("write")),
                readback=item.get("readback"),
            )
        )
    return cases


def compile_case(case: UnifiedCase, target: str) -> tuple[dict | None, str | None]:
    """Return (native_case, missing_reason)."""
    if target not in TARGETS:
        return None, f"未知端 {target}"
    if target not in case.targets:
        return None, f"用例未声明 {target} 端"

    binding = case.bindings.get(target)
    if not binding:
        return None, f"用例声明了 {target} 端但没有提供绑定（bindings.{target}）"

    base = {
        "id": case.id,
        "title": case.title,
        "target": target,
        "source_point": case.source_point,
        "priority": case.priority,
        "type": case.type,
        "write": case.write,
        "readback": case.readback,
    }

    if target in ("api", "web", "h5", "app-android", "app-ios"):
        steps = binding.get("steps")
        if not steps:
            return None, f"{target} 绑定没有 steps"
        native = {**base, "steps": steps}
        if target in ("app-android", "app-ios"):
            # App install / state options are deliberately explicit in the binding.
            for key in ("app", "allow_install", "session", "package", "activity", "bundle_id",
                        "capture_source", "capture_logcat"):
                if key in binding:
                    native[key] = binding[key]
        if target in ("web", "h5") and binding.get("capture_trace"):
            native["capture_trace"] = True
        return native, None

    if target == "db":
        checks = binding.get("checks")
        if not checks:
            return None, "db 绑定没有 checks"
        return {**base, "checks": checks}, None

    if target == "mp-wechat":
        steps = binding.get("steps")
        if not steps:
            return None, "mp-wechat 绑定没有 steps"
        for index, step in enumerate(steps, start=1):
            if not step.get("tool"):
                return None, f"mp-wechat 第 {index} 步缺少 tool"
        return {**base, "steps": steps}, None

    if target == "perf":
        scenario = binding.get("scenario")
        if not scenario:
            return None, "perf 绑定没有 scenario"
        return {**base, "scenario": scenario, "thresholds": binding.get("thresholds")}, None

    return None, f"未实现的端 {target}"


def plan(cases: list[UnifiedCase], targets: list[str] | None = None) -> list[dict]:
    """Expand each case onto the targets it declares.

    A target the case never declared is not a gap - it is simply not in scope.
    A target the *caller explicitly asked for* but the case does not bind IS a
    gap, and gets reported rather than silently dropped.
    """
    explicit = list(targets) if targets else None
    wanted = explicit or sorted({t for case in cases for t in case.targets})

    rows: list[dict] = []
    for case in cases:
        for target in wanted:
            if target not in case.targets:
                if explicit is None:
                    continue  # not in this case's scope; nothing to report
                rows.append(
                    {
                        "case_id": case.id,
                        "title": case.title,
                        "target": target,
                        "compiled": None,
                        "missing": f"用例未声明 {target} 端",
                    }
                )
                continue
            native, missing = compile_case(case, target)
            rows.append(
                {
                    "case_id": case.id,
                    "title": case.title,
                    "target": target,
                    "compiled": native,
                    "missing": missing,
                }
            )
    return rows


def summary(rows: list[dict]) -> dict:
    total = len(rows)
    compiled = sum(1 for row in rows if row["compiled"] is not None)
    return {
        "cases": len({row["case_id"] for row in rows}),
        "projections": total,
        "compiled": compiled,
        "gaps": total - compiled,
        "targets": sorted({row["target"] for row in rows}),
    }


def render_plan(rows: list[dict]) -> str:
    stats = summary(rows)
    lines = ["统一用例编译计划", ""]
    lines.append(
        f"{stats['cases']} 条用例，覆盖 {len(stats['targets'])} 个端，"
        f"共 {stats['projections']} 个投影；可编译 {stats['compiled']}，缺口 {stats['gaps']}"
    )
    lines.append("")
    lines.append("| 用例 | 端 | 状态 | 说明 |")
    lines.append("|---|---|---|---|")
    for row in rows:
        state = "OK" if row["compiled"] is not None else "GAP"
        detail = "已编译" if row["compiled"] is not None else (row["missing"] or "")
        lines.append(f"| `{row['case_id']}` | {row['target']} | {state} | {detail} |")
    lines.append("")
    if stats["gaps"]:
        lines.append("> 缺口不会静默跳过：执行时对应结果判 NOT_RUN，并写明缺哪个端的绑定。")
    return "\n".join(lines)


DEMO_UNIFIED = {
    "cases": [
        {
            "id": "UNI-HEALTH-01",
            "title": "健康检查可用",
            "source_point": "REQ-04",
            "priority": "P0",
            "type": "functional",
            "write": False,
            "targets": ["api", "web"],
            "bindings": {
                "api": {
                    "steps": [{
                        "method": "GET", "path": "/health",
                        "expect": {"status": 200, "json": {"status": "ok"}},
                    }]
                },
                "web": {
                    "steps": [{
                        "action": "expect_visible",
                        "locate": {"role": "heading", "name": "任务管理示例"},
                    }]
                },
            },
        },
        {
            "id": "UNI-ARCH-01",
            "title": "已归档任务不允许编辑",
            "source_point": "REQ-02",
            "priority": "P0",
            "type": "exception",
            "write": True,
            "readback": "GET /tasks/1 → status 仍为 archived",
            "targets": ["api", "web", "h5"],
            "bindings": {
                "api": {
                    "steps": [{
                        "method": "PATCH", "path": "/tasks/1",
                        "body": {"title": "changed"}, "expect": {"status": 409},
                    }]
                },
                "web": {
                    "steps": [{
                        "action": "expect_visible",
                        "locate": {"testid": "save"},
                    }]
                },
                "h5": {
                    "steps": [{
                        "action": "expect_visible",
                        "locate": {"role": "button", "name": "保存"},
                    }]
                },
            },
        },
        {
            "id": "UNI-DB-01",
            "title": "任务表不应有孤立记录",
            "source_point": "REQ-db-01",
            "priority": "P1",
            "type": "data-consistency",
            "targets": ["db"],
            "bindings": {
                "db": {
                    "checks": [{
                        "sql": "SELECT COUNT(*) AS c FROM users",
                        "expect": {"min_rows": 1},
                    }]
                }
            },
        },
        {
            "id": "UNI-PERF-01",
            "title": "健康检查 P95 < 500ms",
            "source_point": "REQ-perf-01",
            "priority": "P2",
            "type": "functional",
            "targets": ["perf"],
            "bindings": {
                "perf": {
                    "scenario": {
                        "vus": 2, "duration": "3s",
                        "requests": [{"method": "GET", "url": "/health",
                                      "name": "health", "expect_status": 200}],
                    },
                    "thresholds": {
                        "http_req_duration": ["p(95)<500"],
                        "http_req_failed": ["rate<0.01"],
                    },
                }
            },
        },
        {
            "id": "UNI-APP-01",
            "title": "APP 首屏显示首页标题",
            "source_point": "REQ-app-01",
            "priority": "P1",
            "type": "functional",
            "targets": ["app-android"],
            "bindings": {
                "app-android": {
                    "session": {"appium:appPackage": "[APP_PACKAGE]",
                                "appium:appActivity": "[APP_ACTIVITY]"},
                    "steps": [{
                        "action": "expect_text",
                        "locate": {"accessibility_id": "home-title"},
                        "value": "Home",
                    }],
                }
            },
        },
    ]
}
