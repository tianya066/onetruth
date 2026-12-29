"""Execute cases and classify every result into one of seven states.

Rules that are enforced here, not in prose:
  * no evidence -> never PASS
  * missing env/precondition -> BLOCKED
  * explicitly skipped -> NOT_RUN
  * undecided rule -> OBSERVATION
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .store import ensure_dir, meta_dir, new_run_id, write_json

STATES = (
    "PASS",
    "FAIL",
    "BLOCKED",
    "NOT_RUN",
    "OBSERVATION",
    "NON_DEFECT",
    "KNOWN_GAP",
)


def _as_list(value) -> list[str]:
    """Accept a string or a list; never iterate a string character by character."""
    if not value:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple, set)):
        return [str(v) for v in value]
    return [str(value)]


def _request(base_url: str, step: dict, timeout: float = 10.0) -> dict:
    url = base_url.rstrip("/") + step["path"]
    method = step.get("method", "GET").upper()
    data = None
    headers = {"Content-Type": "application/json"}
    if step.get("body") is not None:
        data = json.dumps(step["body"]).encode()
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    started = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            status = resp.status
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        status = exc.code
    except OSError as exc:
        return {
            "request": {"method": method, "path": step["path"], "body": step.get("body")},
            "error": f"{type(exc).__name__}: {exc}",
            "elapsed_ms": int((time.time() - started) * 1000),
        }
    try:
        payload = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        payload = {"_raw": raw}
    return {
        "request": {"method": method, "path": step["path"], "body": step.get("body")},
        "response": {"status": status, "json": payload},
        "elapsed_ms": int((time.time() - started) * 1000),
    }


def _matches(step: dict, observed: dict, env: dict) -> tuple[bool, str]:
    expect = step.get("expect") or {}
    if "error" in observed:
        return False, f"请求失败：{observed['error']}"
    resp = observed.get("response") or {}
    if "status" in expect and resp.get("status") != expect["status"]:
        return False, f"期望状态 {expect['status']}，实际 {resp.get('status')}"
    payload = resp.get("json") or {}
    for field, value in (expect.get("json") or {}).items():
        if payload.get(field) != value:
            return False, f"期望 {field}={value!r}，实际 {payload.get(field)!r}"
    for field in expect.get("json_has") or []:
        if field not in payload:
            return False, f"响应缺少字段 {field}"
    return True, "断言通过"


def execute(cases: list[dict], base_url: str, run_dir: Path, env: dict | None = None) -> list[dict]:
    env = env or {}
    evidence_dir = ensure_dir(run_dir / "evidence")
    results: list[dict] = []

    for case in cases:
        started = time.time()
        result = {
            "case_id": case["id"],
            "title": case.get("title", ""),
            "target": case.get("target", "api"),
            "type": case.get("type", "functional"),
            "source_point": case.get("source_point"),
            "write": bool(case.get("write")),
            "verdict": None,
            "reason": "",
            "evidence": [],
            "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        }

        # ---- gates that must be settled before any execution
        required = _as_list(case.get("requires_env"))
        missing = [k for k in required if not env.get(k)]
        if missing:
            result["verdict"] = "BLOCKED"
            result["reason"] = f"缺少环境变量 {', '.join(missing)}，无法执行"
            results.append(result)
            continue
        if case.get("skip_reason"):
            result["verdict"] = "NOT_RUN"
            result["reason"] = case["skip_reason"]
            results.append(result)
            continue
        if not case.get("steps"):
            result["verdict"] = "NOT_RUN"
            result["reason"] = "用例无步骤"
            results.append(result)
            continue

        # ---- execute steps
        observations = []
        ok = True
        for idx, step in enumerate(case["steps"], start=1):
            observed = _request(base_url, step)
            passed, why = _matches(step, observed, env)
            observed["passed"] = passed
            observed["why"] = why
            observations.append(observed)

            ev_path = evidence_dir / f"{case['id']}-step{idx}.json"
            write_json(ev_path, observed)
            result["evidence"].append(
                {
                    "kind": "http",
                    "case_step": idx,
                    "path": str(ev_path.relative_to(run_dir)),
                    "passed": passed,
                }
            )
            if not passed:
                ok = False
                result["reason"] = f"第 {idx} 步：{why}"
                break

        if not ok:
            result["verdict"] = "FAIL"
        elif case.get("observation"):
            result["verdict"] = "OBSERVATION"
            result["reason"] = "行为可复现，但业务口径未裁决；不作为通过或失败"
        elif result["evidence"]:
            result["verdict"] = "PASS"
            result["reason"] = "断言通过，证据已留存"
        else:
            result["verdict"] = "BLOCKED"
            result["reason"] = "没有任何证据，不允许判 PASS"

        result["elapsed_ms"] = int((time.time() - started) * 1000)
        result["steps"] = observations
        results.append(result)

    return results


def run(cases: list[dict], base_url: str, root: Path, env: dict | None = None,
        workers: int = 1) -> dict:
    run_id = new_run_id()
    run_dir = ensure_dir(meta_dir(root) / "runs" / run_id)
    if workers > 1 and len(cases) > 1:
        results = _execute_concurrent(cases, base_url, run_dir, env, workers)
    else:
        results = execute(cases, base_url, run_dir, env)

    counts = {state: 0 for state in STATES}
    for r in results:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1

    summary = {
        "run_id": run_id,
        "base_url": base_url,
        "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "counts": counts,
        "total": len(results),
        "results": results,
        "pass_rate": _pass_rate(counts),
    }
    write_json(run_dir / "summary.json", summary)
    return summary


def _execute_concurrent(cases: list[dict], base_url: str, run_dir: Path,
                        env: dict | None, workers: int) -> list[dict]:
    """Read cases run in parallel; write cases stay serial.

    Parallelising writes is not a speed trade-off, it is a correctness bug:
    two writes on the same fixture can invalidate each other's readback. So the
    scheduler splits the set instead of pretending all cases are independent.
    """
    read_cases = [c for c in cases if not c.get("write")]
    write_cases = [c for c in cases if c.get("write")]

    collected: dict[str, dict] = {}
    if read_cases:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(execute, [case], base_url, run_dir, env): case["id"]
                for case in read_cases
            }
            for future, case_id in futures.items():
                try:
                    collected[case_id] = future.result()[0]
                except Exception as exc:  # noqa: BLE001 - 单条用例任意异常记为结果，不中断整轮运行
                    collected[case_id] = {
                        "case_id": case_id,
                        "title": "",
                        "target": "api",
                        "verdict": "BLOCKED",
                        "reason": f"并发执行异常：{type(exc).__name__}: {exc}",
                        "evidence": [],
                    }

    if write_cases:
        for result in execute(write_cases, base_url, run_dir, env):
            collected[result["case_id"]] = result

    # Preserve the original order: reports are read by humans.
    return [collected[case["id"]] for case in cases if case["id"] in collected]


def _pass_rate(counts: dict) -> str:
    """BLOCKED / NOT_RUN / KNOWN_GAP never enter the denominator."""
    judged = counts.get("PASS", 0) + counts.get("FAIL", 0) + counts.get("OBSERVATION", 0)
    if judged == 0:
        return "N/A"
    return f"{counts['PASS'] * 100 / judged:.1f}%"


def latest_run(root: Path) -> dict | None:
    runs_dir = meta_dir(root) / "runs"
    if not runs_dir.is_dir():
        return None
    candidates = sorted(p for p in runs_dir.iterdir() if (p / "summary.json").is_file())
    if not candidates:
        return None
    return json.loads((candidates[-1] / "summary.json").read_text(encoding="utf-8"))
