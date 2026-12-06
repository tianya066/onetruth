"""Built-in neutral demo: a tiny task API with known defects.

The demo exists to prove the seven-state pipeline, not to look impressive.
"""

from __future__ import annotations

DEMO_REQUIREMENT = """# 任务管理 API 需求 v1

## 1. 任务创建
- 创建任务必须提供 title，缺失时返回 400。
- 创建成功后返回 201 与任务 id。
- 标题为空的字符串是否允许，需求未定义。

## 2. 任务归档
- 归档后的任务不允许再次编辑，编辑必须返回 409。
- 归档操作需要二次确认。

## 3. 任务删除
- 删除后任务不应再被查询到（硬删除）。

## 4. 健康检查
- /health 返回 200 且 status=ok。
"""

DEMO_OPENAPI = {
    "openapi": "3.0.3",
    "info": {"title": "Task API", "version": "1.4.0"},
    "paths": {
        "/health": {"get": {"operationId": "health", "summary": "健康检查", "responses": {"200": {}}}},
        "/tasks": {
            "post": {
                "operationId": "createTask",
                "summary": "创建任务",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["title"],
                                "properties": {"title": {"type": "string"}},
                            }
                        }
                    },
                },
                "responses": {"201": {}, "400": {}},
            },
            "get": {
                "operationId": "listTasks",
                "summary": "任务列表",
                "parameters": [{"name": "owner", "in": "query", "required": False}],
                "responses": {"200": {}},
            },
        },
        "/tasks/{id}": {
            "get": {
                "operationId": "getTask",
                "summary": "查询任务",
                "parameters": [{"name": "id", "in": "path", "required": True}],
                "responses": {"200": {}, "404": {}},
            },
            "patch": {
                "operationId": "updateTask",
                "summary": "编辑任务",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["title"],
                                "properties": {"title": {"type": "string"}},
                            }
                        }
                    },
                },
                "responses": {"200": {}, "409": {}},
            },
            "delete": {
                "operationId": "deleteTask",
                "summary": "删除任务",
                "parameters": [{"name": "id", "in": "path", "required": True}],
                "responses": {"200": {}, "404": {}},
            },
        },
    },
}

DEMO_CASES = {
    "cases": [
        {
            "id": "DEMO-HEALTH-01",
            "title": "健康检查返回 status=ok",
            "target": "api",
            "priority": "P0",
            "type": "functional",
            "source_point": "REQ-04",
            "write": False,
            "steps": [
                {
                    "method": "GET",
                    "path": "/health",
                    "expect": {"status": 200, "json": {"status": "ok"}},
                }
            ],
        },
        {
            "id": "DEMO-CREATE-01",
            "title": "创建任务返回 201 与 id",
            "target": "api",
            "priority": "P0",
            "type": "functional",
            "source_point": "REQ-01",
            "write": True,
            "readback": "GET /tasks/{id} 确认存在",
            "cleanup": None,
            "steps": [
                {
                    "method": "POST",
                    "path": "/tasks",
                    "body": {"title": "demo-task"},
                    "expect": {"status": 201, "json_has": ["id"]},
                }
            ],
        },
        {
            "id": "DEMO-ARCH-01",
            "title": "已归档任务编辑返回 409",
            "target": "api",
            "priority": "P0",
            "type": "exception",
            "source_point": "REQ-02",
            "write": True,
            "readback": "GET /tasks/1 确认状态未变",
            "cleanup": None,
            "steps": [
                {
                    "method": "PATCH",
                    "path": "/tasks/1",
                    "body": {"title": "changed"},
                    "expect": {"status": 409},
                }
            ],
        },
        {
            "id": "DEMO-DELETE-01",
            "title": "删除后任务不可再查询",
            "target": "api",
            "priority": "P1",
            "type": "functional",
            "source_point": "REQ-03",
            "write": True,
            "readback": "GET /tasks/2 期望 404",
            "cleanup": None,
            "steps": [
                {"method": "DELETE", "path": "/tasks/2", "expect": {"status": 200}},
                {"method": "GET", "path": "/tasks/2", "expect": {"status": 404}},
            ],
        },
        {
            "id": "DEMO-EMPTY-01",
            "title": "空标题是否允许（口径未裁决）",
            "target": "api",
            "priority": "P2",
            "type": "boundary",
            "source_point": "REQ-01",
            "write": True,
            "observation": True,
            "readback": "GET /tasks/{id} 查看 title",
            "cleanup": None,
            "steps": [
                {
                    "method": "POST",
                    "path": "/tasks",
                    "body": {"title": ""},
                    "expect": {"status": 201},
                }
            ],
        },
        {
            "id": "DEMO-BLOCKED-01",
            "title": "按 owner 过滤需要访问令牌",
            "target": "api",
            "priority": "P1",
            "type": "permission",
            "source_point": "API-04-HAPPY",
            "requires_env": "DEMO_TOKEN",
            "write": False,
            "steps": [
                {
                    "method": "GET",
                    "path": "/tasks?owner=me",
                    "expect": {"status": 200},
                }
            ],
        },
        {
            "id": "DEMO-PERF-01",
            "title": "创建任务 P95 < 200ms",
            "target": "perf",
            "priority": "P2",
            "type": "functional",
            "source_point": "REQ-01",
            "skip_reason": "需要 k6，本机未安装",
            "write": False,
            "steps": [],
        },
    ]
}
