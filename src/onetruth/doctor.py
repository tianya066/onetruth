"""Environment doctor: available / degraded / blocked.

Never only prints an error: every missing item states what it blocks and how to fix it.
"""

from __future__ import annotations

import os
import shutil
import socket
import sys
from dataclasses import dataclass
from urllib.parse import urlparse

OK, DEGRADE, BLOCK = "可用", "降级可用", "阻断"


@dataclass
class Check:
    item: str
    status: str
    detail: str
    affects: str
    hint: str


def _which(name: str) -> str | None:
    return shutil.which(name)


def _port_open(host: str, port: int, timeout: float = 0.35) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _llm_check() -> Check:
    base = os.environ.get("ONETRUTH_LLM_BASE_URL") or os.environ.get("OPENAI_BASE_URL")
    key = os.environ.get("ONETRUTH_LLM_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not base:
        return Check(
            "模型端点",
            DEGRADE,
            "未配置（AI 功能关闭，手工模式可用）",
            "AI 用例生成 / 归因",
            "export ONETRUTH_LLM_BASE_URL=http://127.0.0.1:11434/v1",
        )
    host = urlparse(base).hostname or "127.0.0.1"
    port = urlparse(base).port or (443 if base.startswith("https") else 80)
    reachable = _port_open(host, port)
    return Check(
        "模型端点",
        OK if reachable else DEGRADE,
        f"{base}（{'可达' if reachable else '不可达'}，Key {'已配置' if key else '缺失'}）",
        "AI 用例生成 / 归因",
        "确认端点与 Key；不可达时切 --no-ai",
    )


def collect() -> list[Check]:
    py_ok = sys.version_info >= (3, 11)
    checks = [
        Check(
            "Python",
            OK if py_ok else BLOCK,
            sys.version.split()[0],
            "平台本身",
            "升级到 3.11+",
        ),
        Check(
            "git",
            OK if _which("git") else DEGRADE,
            _which("git") or "未找到",
            "版本与追溯",
            "安装 git",
        ),
        Check(
            "node",
            OK if _which("node") else DEGRADE,
            _which("node") or "未找到",
            "小程序 / Playwright 辅助",
            "安装 Node.js 20+",
        ),
        Check(
            "docker",
            OK if _which("docker") else DEGRADE,
            _which("docker") or "未找到",
            "示例环境 / 团队模式",
            "安装 Docker（单机模式可不用）",
        ),
        Check(
            "k6",
            OK if _which("k6") else DEGRADE,
            _which("k6") or "未找到",
            "性能用例",
            "安装 k6；缺失时性能用例记 NOT_RUN",
        ),
        Check(
            "adb",
            OK if _which("adb") else DEGRADE,
            _which("adb") or "未找到",
            "Android 真机",
            "安装 platform-tools",
        ),
        Check(
            "微信开发者工具 9420",
            OK if _port_open("127.0.0.1", 9420) else DEGRADE,
            "端口开放" if _port_open("127.0.0.1", 9420) else "端口未开放",
            "微信小程序",
            "开发者工具 → 设置 → 安全 → 开启服务端口（HBuilderX 无 9420）",
        ),
        _llm_check(),
    ]
    return checks


def render(checks: list[Check]) -> str:
    groups = {OK: [], DEGRADE: [], BLOCK: []}
    for c in checks:
        groups.setdefault(c.status, []).append(c)

    lines = ["ONE TRUTH · 环境体检", ""]
    for status in (OK, DEGRADE, BLOCK):
        items = groups.get(status, [])
        lines.append(f"[{status}] {len(items)} 项")
        if not items:
            lines.append("  -")
        for c in items:
            lines.append(f"  - {c.item}: {c.detail}")
            if status != OK:
                lines.append(f"    影响: {c.affects}")
                lines.append(f"    处理: {c.hint}")
        lines.append("")

    blocked = len(groups.get(BLOCK, []))
    degraded = len(groups.get(DEGRADE, []))
    lines.append(f"结论: {'可运行' if not blocked else '存在阻断项'}；降级 {degraded} 项。")
    return "\n".join(lines)


def run(strict: bool = False) -> int:
    checks = collect()
    print(render(checks))
    blocked = [c for c in checks if c.status == BLOCK]
    if blocked and strict:
        return 2
    return 0
