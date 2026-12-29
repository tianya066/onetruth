"""Read-only database assertions.

Safety is structural, not advisory:
  * only SELECT / WITH / PRAGMA are accepted; anything else is refused before connect
  * SQLite is opened with `mode=ro` so even a crafted statement cannot write
  * rows are capped, so a bad query cannot exhaust memory

MySQL / Postgres are reported as NOT_RUN with the driver hint rather than
silently skipped.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from urllib.parse import urlparse

MAX_ROWS = 500
ALLOWED_PREFIXES = ("select", "with", "pragma", "explain")


class ReadOnlyViolation(RuntimeError):
    """Raised when a statement is not read-only."""


def assert_read_only(sql: str) -> str:
    stripped = sql.strip().lstrip("(").strip()
    first = stripped.split(None, 1)[0].lower() if stripped else ""
    if first not in ALLOWED_PREFIXES:
        raise ReadOnlyViolation(
            f"只允许只读语句（SELECT/WITH/PRAGMA/EXPLAIN），收到：{first or '<空>'}"
        )
    lowered = stripped.lower()
    for banned in (" insert ", " update ", " delete ", " drop ", " alter ", " create ",
                   " replace ", " truncate ", " attach ", " detach "):
        if banned in f" {lowered} ":
            raise ReadOnlyViolation(f"语句包含写操作关键字：{banned.strip()}")
    return stripped


def sqlite_path(dsn: str) -> Path:
    """Resolve a SQLite DSN using the same conventions as SQLAlchemy.

    sqlite:///relative.db -> relative to cwd
    sqlite:///./a.db      -> ./a.db
    sqlite:///C:/x.db     -> Windows absolute drive path
    sqlite:////home/x.db  -> POSIX absolute (four slashes)
    plain path            -> used as-is
    """
    if dsn.startswith("sqlite://"):
        raw = dsn[len("sqlite://"):]
        if raw.startswith("//"):
            # four slashes in the DSN -> POSIX absolute path
            return Path("/" + raw.lstrip("/")).expanduser()
        if raw.startswith("/"):
            # three slashes -> relative path (keeps a Windows drive, e.g. /C:/x.db)
            return Path(raw[1:]).expanduser()
        return Path(raw).expanduser()
    return Path(dsn).expanduser()


class DBAdapter:
    target = "db"

    def __init__(self, dsn: str):
        self.dsn = dsn

    @staticmethod
    def available(dsn: str = "") -> tuple[bool, str]:
        if not dsn:
            return False, "未提供数据库连接串（--dsn sqlite:///path.db）"
        if dsn.startswith("sqlite"):
            return True, "SQLite 只读模式（标准库）"
        scheme = urlparse(dsn).scheme or "unknown"
        return False, f"{scheme} 驱动未内置；请安装对应驱动后在适配器注册（v0.6）"

    def _connect(self):
        path = sqlite_path(self.dsn)
        if not path.is_file():
            raise FileNotFoundError(f"数据库文件不存在：{path}")
        return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)

    def run_cases(self, cases: list[dict]) -> list[dict]:
        ok, reason = self.available(self.dsn)
        if not ok:
            return [self._result(case, "NOT_RUN", reason) for case in cases]

        results: list[dict] = []
        try:
            conn = self._connect()
        except Exception as exc:  # noqa: BLE001 - 数据库驱动异常种类不可枚举，统一转为 BLOCKED/FAIL 结果
            return [self._result(case, "BLOCKED", f"无法连接：{exc}") for case in cases]

        try:
            for case in cases:
                results.append(self._run_one(conn, case))
        finally:
            conn.close()
        return results

    def _run_one(self, conn, case: dict) -> dict:
        checks = case.get("checks") or []
        if not checks:
            return self._result(case, "BLOCKED", "用例没有 checks")

        evidence: list[dict] = []
        for idx, check in enumerate(checks, start=1):
            try:
                sql = assert_read_only(check.get("sql", ""))
            except ReadOnlyViolation as exc:
                return self._result(case, "BLOCKED", f"第 {idx} 条：{exc}", evidence)

            try:
                cursor = conn.execute(sql)
                columns = [c[0] for c in cursor.description or []]
                rows = cursor.fetchmany(MAX_ROWS)
            except Exception as exc:  # noqa: BLE001 - 数据库驱动异常种类不可枚举，统一转为 BLOCKED/FAIL 结果
                return self._result(case, "FAIL", f"第 {idx} 条 SQL 执行失败：{exc}", evidence)

            record = {
                "step": idx,
                "sql": sql,
                "columns": columns,
                "rows": [list(row) for row in rows],
                "row_count": len(rows),
            }
            evidence.append(record)

            failure = self._match(check, columns, rows)
            if failure:
                return self._result(case, "FAIL", f"第 {idx} 条：{failure}", evidence)

        return self._result(case, "PASS", "只读断言全部通过", evidence)

    def _match(self, check: dict, columns: list[str], rows: list) -> str | None:
        expect = check.get("expect") or {}
        if "row_count" in expect and len(rows) != expect["row_count"]:
            return f"期望 {expect['row_count']} 行，实际 {len(rows)} 行"
        if "min_rows" in expect and len(rows) < expect["min_rows"]:
            return f"期望至少 {expect['min_rows']} 行，实际 {len(rows)} 行"
        if "max_rows" in expect and len(rows) > expect["max_rows"]:
            return f"期望最多 {expect['max_rows']} 行，实际 {len(rows)} 行"
        if "values" in expect:
            column = expect.get("column")
            if not column or column not in columns:
                return f"期望列 {column!r} 不在结果列 {columns} 中"
            idx = columns.index(column)
            actual = sorted({row[idx] for row in rows})
            wanted = sorted(set(expect["values"]))
            if actual != wanted:
                return f"列 {column} 期望 {wanted}，实际 {actual}"
        if "unique" in expect:
            column = expect["unique"]
            if column not in columns:
                return f"唯一性检查的列 {column!r} 不存在"
            idx = columns.index(column)
            values = [row[idx] for row in rows]
            if len(values) != len(set(values)):
                return f"列 {column} 存在重复值"
        return None

    @staticmethod
    def _result(case: dict, verdict: str, reason: str, evidence: list | None = None) -> dict:
        return {
            "case_id": case.get("id", "?"),
            "title": case.get("title", ""),
            "target": "db",
            "source_point": case.get("source_point"),
            "verdict": verdict,
            "reason": reason,
            "evidence": evidence or [],
        }
