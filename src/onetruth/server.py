"""Team report service: share run results with token-scoped access.

Deliberately small and dependency-free:
  * runs are read from `.onetruth/runs/*/summary.json` (or a Postgres index)
  * three roles via two tokens: viewer (read) and reporter (read + upload)
  * binds loopback by default; remote binding must be explicit
  * every access is appended to an audit log

Postgres support is behind psycopg: absent the driver the service says so and
falls back to the file store rather than pretending.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

MAX_UPLOAD = 8 * 1024 * 1024


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


@dataclass
class Role:
    name: str
    can_read: bool
    can_write: bool


VIEWER = Role("viewer", True, False)
REPORTER = Role("reporter", True, True)


class FileStore:
    kind = "file"

    def __init__(self, root: Path):
        self.root = Path(root)
        self.runs = self.root / ".onetruth" / "runs"

    def list_runs(self) -> list[dict]:
        if not self.runs.is_dir():
            return []
        items = []
        for path in sorted(self.runs.glob("*/summary.json"), reverse=True):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            items.append(_row(data))
        return items

    def get(self, run_id: str) -> dict | None:
        path = self.runs / run_id / "summary.json"
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None

    def save(self, summary: dict) -> None:
        run_id = summary.get("run_id")
        if not run_id:
            raise ValueError("summary 缺少 run_id")
        target = self.runs / run_id
        target.mkdir(parents=True, exist_ok=True)
        (target / "summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )


class PostgresStore:
    """Optional: requires psycopg and a reachable database."""

    kind = "postgres"

    def __init__(self, dsn: str):
        try:
            import psycopg  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "Postgres 存储需要 psycopg：pip install 'psycopg[binary]'"
            ) from exc
        self.psycopg = psycopg
        self.dsn = dsn
        self._ensure_schema()

    def _connect(self):
        return self.psycopg.connect(self.dsn)

    def _ensure_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS ott_runs (
                    run_id TEXT PRIMARY KEY,
                    kind TEXT,
                    finished_at TEXT,
                    total INTEGER,
                    counts JSONB,
                    pass_rate TEXT,
                    summary JSONB NOT NULL
                )
                """
            )

    def list_runs(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT run_id, kind, finished_at, total, counts, pass_rate "
                "FROM ott_runs ORDER BY finished_at DESC"
            ).fetchall()
        return [
            {
                "run_id": r[0], "kind": r[1], "finished_at": r[2],
                "total": r[3], "counts": r[4], "pass_rate": r[5],
            }
            for r in rows
        ]

    def get(self, run_id: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT summary FROM ott_runs WHERE run_id = %s", (run_id,)
            ).fetchone()
        return row[0] if row else None

    def save(self, summary: dict) -> None:
        run_id = summary.get("run_id")
        if not run_id:
            raise ValueError("summary 缺少 run_id")
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO ott_runs (run_id, kind, finished_at, total, counts, pass_rate, summary)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (run_id) DO UPDATE SET
                    kind = EXCLUDED.kind,
                    finished_at = EXCLUDED.finished_at,
                    total = EXCLUDED.total,
                    counts = EXCLUDED.counts,
                    pass_rate = EXCLUDED.pass_rate,
                    summary = EXCLUDED.summary
                """,
                (
                    run_id,
                    summary.get("kind"),
                    summary.get("finished_at"),
                    summary.get("total"),
                    json.dumps(summary.get("counts") or {}),
                    summary.get("pass_rate"),
                    json.dumps(summary),
                ),
            )


def _row(summary: dict) -> dict:
    return {
        "run_id": summary.get("run_id"),
        "kind": summary.get("kind", "run"),
        "finished_at": summary.get("finished_at"),
        "total": summary.get("total"),
        "counts": summary.get("counts") or {},
        "pass_rate": summary.get("pass_rate"),
    }


def make_store(root: Path, dsn: str | None) -> tuple[object, str]:
    if dsn and dsn.startswith(("postgres://", "postgresql://")):
        try:
            return PostgresStore(dsn), "postgres"
        except Exception as exc:  # noqa: BLE001
            return FileStore(root), f"postgres 不可用（{exc}），已回退文件存储"
    return FileStore(root), "file"


@dataclass
class ServerConfig:
    root: Path
    host: str = "127.0.0.1"
    port: int = 8787
    view_token: str = ""
    write_token: str = ""
    store_dsn: str | None = None


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "OneTruthTeam/1.0"

    config: ServerConfig = None  # type: ignore[assignment]
    store = None

    # ------------------------------------------------------------------ helpers
    def log_message(self, fmt, *args):
        pass

    def _audit(self, role: str, action: str, detail: str = "") -> None:
        path = self.config.root / ".onetruth" / "team" / "audit.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "ts": _now(),
            "client": self.client_address[0],
            "role": role,
            "action": action,
            "detail": detail,
        }
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def _role(self) -> Role | None:
        header = self.headers.get("Authorization") or ""
        token = header[7:].strip() if header.lower().startswith("bearer ") else ""
        token = token or self.headers.get("X-OTT-Token") or ""
        if not token:
            return None
        if self.config.write_token and secrets.compare_digest(token, self.config.write_token):
            return REPORTER
        if self.config.view_token and secrets.compare_digest(token, self.config.view_token):
            return VIEWER
        return None

    def _send(self, status: int, body: bytes, ctype: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload) -> None:
        self._send(status, json.dumps(payload, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def _html(self, status: int, text: str) -> None:
        self._send(status, text.encode("utf-8"), "text/html; charset=utf-8")

    # --------------------------------------------------------------------- GET
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/healthz":
            return self._json(200, {"ok": True, "store": getattr(self.store, "kind", "?")})

        role = self._role()
        if role is None or not role.can_read:
            return self._json(401, {"error": "需要访问令牌（Authorization: Bearer <token>）"})
        self._audit(role.name, "read", path)

        if path == "/":
            return self._html(200, _index_html(self.store.list_runs()))

        if path == "/api/runs":
            return self._json(200, {"runs": self.store.list_runs()})

        if path.startswith("/api/runs/"):
            run_id = path[len("/api/runs/"):].strip("/")
            summary = self.store.get(run_id)
            if summary is None:
                return self._json(404, {"error": f"未找到 run {run_id}"})
            return self._json(200, summary)

        if path.startswith("/runs/"):
            run_id = path[len("/runs/"):].strip("/")
            summary = self.store.get(run_id)
            if summary is None:
                return self._html(404, "<h1>未找到该运行</h1>")
            return self._html(200, _run_html(summary))

        return self._json(404, {"error": "not found"})

    # -------------------------------------------------------------------- POST
    def do_POST(self):
        path = urlparse(self.path).path
        role = self._role()
        if role is None or not role.can_write:
            return self._json(401, {"error": "需要上报令牌"})

        if path != "/api/runs":
            return self._json(404, {"error": "not found"})

        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_UPLOAD:
            return self._json(413, {"error": f"请求体超过 {MAX_UPLOAD} 字节"})
        raw = self.rfile.read(length) if length else b""
        try:
            summary = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._json(400, {"error": "请求体不是合法 JSON"})

        if not summary.get("run_id") or "counts" not in summary:
            return self._json(400, {"error": "summary 至少需要 run_id 与 counts"})

        counts = summary.get("counts") or {}
        if not isinstance(counts, dict):
            return self._json(400, {"error": "counts 必须是对象"})

        self.store.save(summary)
        self._audit(role.name, "upload", summary["run_id"])
        return self._json(201, {"ok": True, "run_id": summary["run_id"]})


def _index_html(rows: list[dict]) -> str:
    items = "".join(
        f"<tr><td><a href='/runs/{r['run_id']}'>{r['run_id']}</a></td>"
        f"<td>{r.get('kind', '')}</td><td>{r.get('total', '')}</td>"
        f"<td>{_counts_badge(r.get('counts') or {})}</td>"
        f"<td>{r.get('pass_rate') or 'N/A'}</td>"
        f"<td>{r.get('finished_at') or ''}</td></tr>"
        for r in rows
    ) or "<tr><td colspan='6'>还没有运行记录</td></tr>"
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>ONE TRUTH · 团队报告</title>
<style>
body{{font:15px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif;margin:0;background:#0b1220;color:#e2e8f0}}
main{{max-width:1000px;margin:0 auto;padding:32px 20px}}
h1{{font-size:24px}} a{{color:#22d3ee}}
table{{width:100%;border-collapse:collapse;margin-top:18px;font-size:14px}}
th,td{{border:1px solid #1e293b;padding:9px 12px;text-align:left}}
th{{background:#111a2b}} .muted{{color:#94a3b8}}
.badge{{display:inline-block;padding:2px 8px;border-radius:6px;margin-right:6px;font-size:12px}}
</style></head><body><main>
<h1>ONE TRUTH · 团队报告</h1>
<p class="muted">不接受没有证据的通过。此页面只读，写入需要上报令牌。</p>
<table><thead><tr><th>运行</th><th>类型</th><th>总数</th><th>七态</th><th>通过率</th><th>完成时间</th></tr></thead>
<tbody>{items}</tbody></table>
</main></body></html>"""


def _counts_badge(counts: dict) -> str:
    colors = {"PASS": "#065f46", "FAIL": "#7f1d1d", "BLOCKED": "#78350f",
              "NOT_RUN": "#334155", "OBSERVATION": "#1e3a8a"}
    parts = []
    for state, value in counts.items():
        if not value:
            continue
        color = colors.get(state, "#334155")
        parts.append(f'<span class="badge" style="background:{color}">{state} {value}</span>')
    return "".join(parts) or "—"


def _run_html(summary: dict) -> str:
    rows = "".join(
        f"<tr><td>{r.get('case_id')}</td><td>{r.get('target', '')}</td>"
        f"<td><strong>{r.get('verdict')}</strong></td>"
        f"<td>{(r.get('reason') or '')[:200]}</td></tr>"
        for r in (summary.get("results") or [])[:500]
    )
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>{summary.get('run_id')} · ONE TRUTH</title>
<style>
body{{font:15px/1.6 system-ui,sans-serif;margin:0;background:#0b1220;color:#e2e8f0}}
main{{max-width:1100px;margin:0 auto;padding:32px 20px}}
table{{width:100%;border-collapse:collapse;margin-top:16px;font-size:13px}}
th,td{{border:1px solid #1e293b;padding:8px 10px;text-align:left;vertical-align:top}}
th{{background:#111a2b}} a{{color:#22d3ee}}
</style></head><body><main>
<p><a href="/">← 返回列表</a></p>
<h1>{summary.get('run_id')}</h1>
<p>{_counts_badge(summary.get('counts') or {})}</p>
<p>通过率 {summary.get('pass_rate')} · 共 {summary.get('total')} 条 · {summary.get('finished_at') or ''}</p>
<table><thead><tr><th>用例</th><th>端</th><th>状态</th><th>原因</th></tr></thead>
<tbody>{rows}</tbody></table>
</main></body></html>"""


def build_server(config: ServerConfig) -> ThreadingHTTPServer:
    store, note = make_store(config.root, config.store_dsn)
    handler = type("BoundHandler", (Handler,), {"config": config, "store": store})
    httpd = ThreadingHTTPServer((config.host, config.port), handler)
    httpd.store_note = note  # type: ignore[attr-defined]
    return httpd


def generate_tokens() -> tuple[str, str]:
    return secrets.token_urlsafe(24), secrets.token_urlsafe(24)


def is_loopback(host: str) -> bool:
    return host in ("127.0.0.1", "localhost", "::1")
