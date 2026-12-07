"""Neutral demo page for the locator chain.

The page intentionally mixes good and bad accessibility so the chain has
something to degrade over: one button has a testid, one has only text, one is
reachable only by coordinates.
"""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DEMO_HTML = """<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"><title>OTT demo</title></head>
<body>
  <header>
    <img alt="logo" src="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7">
    <h1>任务管理示例</h1>
  </header>

  <form aria-label="create">
    <label for="title">名称</label>
    <input id="title" name="title" placeholder="请输入任务名称">
    <button data-testid="save" type="submit">保存</button>
  </form>

  <ul id="tasks">
    <li>任务一</li>
    <li>任务二</li>
  </ul>

  <button>删除</button>

  <div id="danger" class="btn danger" style="width:120px;height:32px">危险操作</div>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/a11y":
            body = A11Y_DEMO_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/hidden":
            body_text = DEMO_HTML.replace(
                '<div id="danger" class="btn danger" style="width:120px;height:32px">',
                '<div id="danger" class="btn danger" style="display:none;width:120px;height:32px">',
            )
            body = body_text.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        # A detail route that echoes the id, so cross-target chains can prove
        # that a value created via the API actually reached the page.
        if path.startswith("/tasks/"):
            task_id = path.rsplit("/", 1)[-1]
            body_text = DEMO_HTML.replace(
                "<h1>任务管理示例</h1>",
                f'<h1>任务管理示例</h1><p data-testid="task-id">任务 ID：{task_id}</p>',
            )
            body = body_text.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        body = DEMO_HTML.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


# A deliberately inaccessible page: each block trips exactly one rule, so the
# a11y demo shows real coverage instead of a single lucky finding.
A11Y_DEMO_HTML = """<!doctype html>
<html>
<head><meta charset="utf-8"><title>a11y demo</title></head>
<body>
  <h1>可访问性示例</h1>
  <h4>跳级标题</h4>

  <img src="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7">

  <form>
    <input name="email" type="text">
    <select name="city"><option>北京</option></select>
    <textarea name="note"></textarea>
  </form>

  <button></button>
  <a href="/x"></a>

  <div class="btn primary">提交</div>
  <p style="color:#d0d0d0;background:#ffffff">这段文字对比度很低</p>
  <div aria-hidden="true"><button>隐藏但仍可聚焦</button></div>
</body>
</html>
"""


class WebDemoServer:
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


# Locator demo cases: each one pins which level should match and why.
LOCATOR_DEMO = [
    {
        "id": "LOC-TESTID-01",
        "title": "有 data-testid 时首选 testid",
        "locate": {"testid": "save"},
        "expect_level": "testid",
    },
    {
        "id": "LOC-TEXT-02",
        "title": "无 testid 时降级到文本",
        "locate": {"testid": "delete", "text": "删除"},
        "expect_level": "text",
    },
    {
        "id": "LOC-ROLE-03",
        "title": "按可访问性角色定位输入框",
        "locate": {"role": "textbox", "name": "名称"},
        "expect_level": "role",
    },
    {
        "id": "LOC-CSS-04",
        "title": "CSS 选择器定位",
        "locate": {"css": "#title"},
        "expect_level": "css",
    },
    {
        "id": "LOC-VISUAL-05",
        "title": "视觉提示定位图像",
        "locate": {"visual": "logo"},
        "expect_level": "visual",
    },
    {
        "id": "LOC-WRITE-COORD-06",
        "title": "写操作仅有坐标时必须拒绝",
        "locate": {"x": 120, "y": 300, "write": True},
        "expect_level": None,
        "expect_blocked": True,
    },
    {
        "id": "LOC-MISS-07",
        "title": "全部级别未命中时失败",
        "locate": {"testid": "nope", "text": "不存在的文本"},
        "expect_level": None,
        "expect_blocked": False,
        "expect_not_found": True,
    },
]
