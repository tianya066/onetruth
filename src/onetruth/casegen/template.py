"""Rule-based case drafts. No model required; output is always a draft.

Every generated case keeps source_point and anchor so the chain stays intact.
"""

from __future__ import annotations

DEPTH_MAX = {"lite": 1, "standard": 2, "full": 3}

ASSERTIONS = {
    "functional": ["返回成功（业务码/状态推进）", "回读结果与请求一致"],
    "exception": ["返回明确错误码与提示", "无副作用（回读未变更）"],
    "boundary": ["边界值被接受或明确拒绝", "越界时返回可读错误"],
    "permission": ["无权限时被拒绝", "有权限时可执行"],
    "concurrency": ["仅一次成功，其余返回冲突", "数据无重复写入"],
    "data-consistency": ["汇总与明细一致", "回滚后状态复原"],
}


def generate(points: list[dict], endpoints: list[dict], depth: str = "standard") -> dict:
    limit = DEPTH_MAX.get(depth, 2)
    endpoint_index = {(e["method"], e["path"]): e for e in endpoints}
    cases: list[dict] = []
    questions: list[str] = []

    for point in points:
        base = point["title"]
        kind = point.get("type") or "functional"
        made = 0

        cases.append(_case(point, base, kind, 1, endpoint_index))
        made += 1

        if made < limit and point["id"].startswith("API-"):
            cases.append(_case(point, base + "（重复调用）", "concurrency", 2, endpoint_index))
            made += 1

        if made < limit and kind == "functional":
            cases.append(_case(point, base + "（参数缺失）", "exception", 3, endpoint_index))
            made += 1

    for case in cases:
        if case["write"]:
            questions.append(
                f"{case['id']}: 写操作的清理方式未定义，需人工补充 readback/cleanup。"
            )

    if not endpoints:
        questions.append("未摄取接口契约：断言字段无法确定，需补充 OpenAPI。")

    return {"cases": cases, "duplicates": [], "open_questions": list(dict.fromkeys(questions))}


def _case(point: dict, title: str, kind: str, n: int, endpoint_index: dict) -> dict:
    endpoint = None
    if point["id"].startswith("API-"):
        ep_id = point["id"].rsplit("-", 1)[0]
        endpoint = next((e for e in endpoint_index.values() if e["id"] == ep_id), None)

    write = bool(endpoint and endpoint.get("write"))
    case = {
        "id": f"{point['id']}-C{n}",
        "title": title,
        "target": "api" if endpoint else "web",
        "priority": "P0" if kind in ("functional", "exception") else "P1",
        "type": kind,
        "steps": _steps(endpoint, kind),
        "assertions": list(ASSERTIONS.get(kind, ASSERTIONS["functional"])),
        "write": write,
        "readback": "回读资源状态" if write else None,
        "cleanup": None,
        "observe_window": None,
        "source_point": point["id"],
        "anchor": point.get("anchor"),
        "needs_review": True,
        "confidence": 0.5,
    }
    return case


def _steps(endpoint: dict | None, kind: str) -> list[str]:
    if endpoint:
        label = f"{endpoint['method']} {endpoint['path']}"
        if kind == "exception":
            return [f"构造缺失必填参数的请求：{label}", "发送请求", "读取响应与副作用"]
        return [f"准备前置数据", f"调用 {label}", "回读结果"]
    return ["准备测试数据", "执行操作", "观察结果并取证"]
