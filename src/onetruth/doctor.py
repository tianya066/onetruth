"""Environment doctor: available / degraded / blocked.

Every missing item states what it blocks *and* the exact install command for the
current platform, because "not found" without a next step is not a diagnosis.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import socket
import sys
from dataclasses import dataclass, field
from urllib.parse import urlparse

OK, DEGRADE, BLOCK = "可用", "降级可用", "阻断"


@dataclass
class Check:
    item: str
    status: str
    detail: str
    affects: str
    hint: str
    install: dict[str, str] = field(default_factory=dict)
    optional: bool = True

    def install_command(self) -> str:
        key = platform_key()
        return self.install.get(key) or self.install.get("any") or ""

    def as_dict(self) -> dict:
        return {
            "item": self.item,
            "status": self.status,
            "detail": self.detail,
            "affects": self.affects,
            "hint": self.hint,
            "install": self.install_command(),
            "optional": self.optional,
        }


def platform_key() -> str:
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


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
    install = {
        "any": "ollama pull qwen2.5:7b && export ONETRUTH_LLM_BASE_URL=http://127.0.0.1:11434/v1",
    }
    if not base:
        return Check(
            "模型端点",
            DEGRADE,
            "未配置（AI 功能关闭，手工模式可用）",
            "AI 用例生成 / 归因",
            "配置 OpenAI 兼容端点，或用本地 Ollama",
            install,
        )
    parsed = urlparse(base)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or (443 if base.startswith("https") else 80)
    reachable = _port_open(host, port)
    return Check(
        "模型端点",
        OK if reachable else DEGRADE,
        f"{base}（{'可达' if reachable else '不可达'}，Key {'已配置' if key else '缺失'}）",
        "AI 用例生成 / 归因",
        "确认端点与 Key；不可达时用 --no-ai",
        install,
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
            {
                "windows": "winget install Python.Python.3.12",
                "macos": "brew install python@3.12",
                "linux": "sudo apt install python3.12",
            },
            optional=False,
        ),
        Check(
            "git",
            OK if _which("git") else DEGRADE,
            _which("git") or "未找到",
            "版本控制与追溯",
            "安装 git",
            {
                "windows": "winget install Git.Git",
                "macos": "brew install git",
                "linux": "sudo apt install git",
            },
        ),
        Check(
            "node",
            OK if _which("node") else DEGRADE,
            _which("node") or "未找到",
            "小程序 / Playwright 辅助",
            "安装 Node.js 20+",
            {
                "windows": "winget install OpenJS.NodeJS.LTS",
                "macos": "brew install node@20",
                "linux": "curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash - && sudo apt install nodejs",
            },
        ),
        Check(
            "playwright",
            OK if _which("playwright") else DEGRADE,
            _which("playwright") or "未找到",
            "Web / H5 用例",
            "安装浏览器后再跑 UI 用例",
            {
                "any": "pip install playwright && playwright install --with-deps chromium",
            },
        ),
        Check(
            "docker",
            OK if _which("docker") else DEGRADE,
            _which("docker") or "未找到",
            "容器化运行 / 示例环境",
            "安装 Docker Desktop 或 engine",
            {
                "windows": "winget install Docker.DockerDesktop",
                "macos": "brew install --cask docker",
                "linux": "curl -fsSL https://get.docker.com | sh",
            },
        ),
        Check(
            "k6",
            OK if _which("k6") else DEGRADE,
            _which("k6") or "未找到",
            "性能用例",
            "安装 k6；缺失时性能用例记 NOT_RUN",
            {
                "windows": "winget install k6.k6",
                "macos": "brew install k6",
                "linux": "sudo snap install k6",
            },
        ),
        Check(
            "adb",
            OK if _which("adb") else DEGRADE,
            _which("adb") or "未找到（模拟器用户可设 ONETRUTH_ADB_PATH）",
            "Android 真机",
            "安装 platform-tools",
            {
                "windows": "winget install Google.PlatformTools",
                "macos": "brew install android-platform-tools",
                "linux": "sudo apt install android-tools-adb",
            },
        ),
        Check(
            "微信开发者工具 9420",
            OK if _port_open("127.0.0.1", 9420) else DEGRADE,
            "端口开放" if _port_open("127.0.0.1", 9420) else "端口未开放",
            "微信小程序",
            "开发者工具 → 设置 → 安全 → 开启服务端口（HBuilderX 无 9420）",
            {"any": "微信开发者工具 → 设置 → 安全设置 → 打开「服务端口」"},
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
                cmd = c.install_command()
                if cmd:
                    lines.append(f"    安装: {cmd}")
        lines.append("")

    blocked = len(groups.get(BLOCK, []))
    degraded = len(groups.get(DEGRADE, []))
    lines.append(
        f"结论: {'可运行' if not blocked else '存在阻断项'}；降级 {degraded} 项。"
    )
    if degraded:
        lines.append("降级项不阻止核心流程，但相关端的用例会记 NOT_RUN 或 BLOCKED。")
    return "\n".join(lines)


def as_json(checks: list[Check]) -> str:
    blocked = [c for c in checks if c.status == BLOCK]
    return json.dumps(
        {
            "platform": platform_key(),
            "python": sys.version.split()[0],
            "ready": not blocked,
            "counts": {
                "ok": sum(1 for c in checks if c.status == OK),
                "degraded": sum(1 for c in checks if c.status == DEGRADE),
                "blocked": len(blocked),
            },
            "checks": [c.as_dict() for c in checks],
        },
        ensure_ascii=False,
        indent=2,
    )


def run(strict: bool = False, as_json_output: bool = False) -> int:
    checks = collect()
    print(as_json(checks) if as_json_output else render(checks))
    blocked = [c for c in checks if c.status == BLOCK]
    if blocked and strict:
        return 2
    return 0
