"""Intentionally insecure demo service.

Used only by `ott secure --demo` to prove the checks work. Every flaw here is
deliberate; nothing in this file should ever be copied into a real service.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

TASKS = {1: "task one", 2: "task two", 3: "task three"}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def _send(self, status: int, body: str, extra: dict | None = None) -> None:
        data = body.encode("utf-8", errors="replace")
        self.send_response(status)
        # DELIBERATE: no CSP / HSTS / nosniff / frame-options / referrer-policy
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        # DELIBERATE: fingerprint leak
        self.send_header("X-Powered-By", "OneTruthDemo/0.1")
        self.send_header("Server", "PythonDemo/3.12")
        # DELIBERATE: cookie without HttpOnly / Secure / SameSite
        self.send_header("Set-Cookie", "session=demo-session-value; Path=/")
        # DELIBERATE: CORS reflects any origin
        origin = self.headers.get("Origin")
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Credentials", "true")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path == "/health":
            return self._send(200, '{"status":"ok"}')

        if path == "/admin":
            # DELIBERATE: no authentication at all
            return self._send(200, "<h1>admin panel</h1><p>users=42</p>")

        if path == "/api/profile":
            # DELIBERATE: any bearer token is accepted
            return self._send(200, '{"user":"demo","role":"admin"}')

        if path == "/tasks":
            q = (query.get("q") or [""])[0]
            # DELIBERATE: reflected XSS
            if "<ott-probe>" in q:
                return self._send(200, f"<p>results for {q}</p>")
            # DELIBERATE: error-based SQL injection marker
            if "'" in q:
                return self._send(
                    200,
                    "<p>You have an error in your SQL syntax; "
                    "check the manual that corresponds to your MySQL server version</p>",
                )
            return self._send(200, "<p>task list</p>")

        if path.startswith("/tasks/"):
            ident = path.rsplit("/", 1)[-1]
            if ident == "not-a-number":
                # DELIBERATE: stack trace leak
                return self._send(
                    500,
                    "Traceback (most recent call last):\n"
                    '  File "app.py", line 42, in get_task\n'
                    "ValueError: invalid literal for int()\n",
                )
            try:
                task_id = int(ident)
            except ValueError:
                return self._send(404, "not found")
            if task_id in TASKS:
                # DELIBERATE: no object-level authorization (IDOR)
                return self._send(200, f'{{"id":{task_id},"title":"{TASKS[task_id]}"}}')
            return self._send(404, "not found")

        if path == "/files":
            # DELIBERATE: directory listing
            return self._send(200, "<a href='../'>Parent</a><ul><li>secret.txt</li></ul>")

        return self._send(404, "<h1>not found</h1>")

    def do_PUT(self):
        # DELIBERATE: risky method open on root
        return self._send(200, "put accepted")

    def do_DELETE(self):
        return self._send(200, "delete accepted")

    def do_TRACE(self):
        return self._send(200, "trace accepted")

    def do_OPTIONS(self):
        return self._send(204, "")


class InsecureDjangoServer:
    def __init__(self, host: str = "127.0.0.1", port: int = 0):
        self.httpd = ThreadingHTTPServer((host, port), Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()
