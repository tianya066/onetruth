"""Adapter SPI and capability matrix.

An adapter is optional by design: if its toolchain is missing it reports
NOT_RUN with the install command, never a fake result.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Capability:
    target: str
    name: str
    available: bool
    reason: str
    install: str

    def as_dict(self) -> dict:
        return {
            "target": self.target,
            "name": self.name,
            "available": self.available,
            "reason": self.reason,
            "install": self.install,
        }


def capabilities() -> list[Capability]:
    from .web import WebAdapter

    caps = [
        Capability("api", "HTTP 接口", True, "标准库 httpx 等价实现", ""),
        Capability("db", "数据库只读断言", False, "v0.5 计划", "见 ROADMAP"),
    ]
    available, reason = WebAdapter.available()
    caps.append(
        Capability(
            "web",
            "浏览器（Playwright）",
            available,
            reason,
            "pip install playwright && playwright install --with-deps chromium",
        )
    )
    caps.append(Capability("perf", "性能（k6）", False, "v0.5 计划", "见 docs/DEPLOYMENT.md"))
    caps.append(Capability("mp-wechat", "微信小程序", False, "v0.5 计划", "开启开发者工具 9420 端口"))
    return caps


def render_matrix(caps: list[Capability]) -> str:
    lines = ["目标端能力矩阵", "", "| 端 | 名称 | 可用 | 说明 |", "|---|---|---|---|"]
    for cap in caps:
        mark = "✅" if cap.available else "⬜"
        lines.append(f"| {cap.target} | {cap.name} | {mark} | {cap.reason} |")
    lines.append("")
    lines.append("缺失项不阻止其他端执行；相关用例会记 NOT_RUN 并写明原因。")
    return "\n".join(lines)
