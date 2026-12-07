"""In-process demo server: a tiny Task API with three intentional defects.

Defects (kept on purpose, the demo is about judging not about passing):
  1. archived task can still be edited  -> real product bug
  2. /tasks?owner= needs a token        -> environment dependency
  3. empty title accepted               -> rule not decided yet
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STATE: dict = {}


def _seed() -> None:
    STATE.clear()
    STATE["tasks"] = {
        1: {"id": 1, "title": "archived task", "status": "archived"},
        2: {"id": 2, "title": "live task", "status": "active"},
    }
    STATE["next_id"] = 3


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # silence
        pass

    # ---------------------------------------------------------------- helpers
    def _send(self, status: int, payload: dict | None = None) -> None:
        body = json.dumps(payload or {}, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except json.JSONDecodeError:
            return {}

    def _path_id(self) -> int | None:
        parts = self.path.split("?")[0].strip("/").split("/")
        if len(parts) == 2 and parts[0] == "tasks":
            try:
                return int(parts[1])
            except ValueError:
                return None
        return None

    # ---------------------------------------------------------------- routes
    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/health":
            return self._send(200, {"status": "ok"})
        if path == "/tasks":
            if "owner=" in self.path and not self.headers.get("X-Token"):
                return self._send(401, {"error": "token required"})
            return self._send(200, {"items": list(STATE["tasks"].values())})
        task_id = self._path_id()
        if task_id is not None:
            task = STATE["tasks"].get(task_id)
            if task is None:
                return self._send(404, {"error": "not found"})
            return self._send(200, task)
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path.split("?")[0] != "/tasks":
            return self._send(404, {"error": "not found"})
        body = self._body()
        if "title" not in body:
            return self._send(400, {"error": "title required"})
        # DEFECT 3: empty title accepted, rule not decided yet
        task_id = STATE["next_id"]
        STATE["next_id"] += 1
        STATE["tasks"][task_id] = {"id": task_id, "title": body["title"], "status": "active"}
        return self._send(201, STATE["tasks"][task_id])

    def do_PATCH(self):
        task_id = self._path_id()
        if task_id is None:
            return self._send(404, {"error": "not found"})
        task = STATE["tasks"].get(task_id)
        if task is None:
            return self._send(404, {"error": "not found"})
        # DEFECT 1: archived tasks must reject edits with 409, but we allow them
        body = self._body()
        if "title" in body:
            task["title"] = body["title"]
        return self._send(200, task)

    def do_DELETE(self):
        task_id = self._path_id()
        if task_id is None:
            return self._send(404, {"error": "not found"})
        if STATE["tasks"].pop(task_id, None) is None:
            return self._send(404, {"error": "not found"})
        return self._send(200, {"deleted": task_id})


class DemoServer:
    def __init__(self, host: str = "127.0.0.1", port: int = 0):
        _seed()
        self.httpd = _QuietServer((host, port), Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> "DemoServer":
        self.thread.start()
        return self

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()


class _QuietServer(ThreadingHTTPServer):
    """Benchmark clients close keep-alive sockets abruptly; that is not an error."""

    daemon_threads = True

    def handle_error(self, request, client_address):
        import sys

        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, BrokenPipeError, ConnectionAbortedError)):
            return
        super().handle_error(request, client_address)
