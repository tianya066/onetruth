"""Chain integrity check.

Three orphan kinds must fail the command:
  1. a case with no source_point  (cannot walk back to a requirement)
  2. a PASS with no evidence       (a claim without proof)
  3. a result with no case         (a number without a test)
"""

from __future__ import annotations

from pathlib import Path

from .store import meta_dir, read_json


def check(root: Path, run_summary: dict | None, cases: list[dict]) -> list[str]:
    problems: list[str] = []

    case_ids = {c["id"] for c in cases}
    for case in cases:
        if not case.get("source_point"):
            problems.append(f"[孤儿用例] {case['id']} 没有 source_point，无法回溯到需求")
        if case.get("write") and not case.get("readback"):
            problems.append(f"[写操作无回读] {case['id']} 标为写操作但未给 readback")

    if run_summary:
        for result in run_summary.get("results", []):
            if result["case_id"] not in case_ids:
                problems.append(f"[孤儿结果] {result['case_id']} 在用例库中不存在")
            if result["verdict"] == "PASS" and not result.get("evidence"):
                problems.append(f"[无证据的 PASS] {result['case_id']} 判为 PASS 但没有任何证据")
            if result["verdict"] == "PASS" and not result.get("source_point"):
                problems.append(f"[无来源的 PASS] {result['case_id']} 没有来源需求点")

    return problems


def load_cases(root: Path) -> list[dict]:
    data = read_json(meta_dir(root) / "cases" / "cases.json", {"cases": []})
    return data.get("cases", [])
