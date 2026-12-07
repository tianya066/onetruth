"""WeChat mini-program adapter: dependency probe only.

Actually driving a mini program requires 微信开发者工具 with the automation port
(9420) open plus `miniprogram-automator` over Node. That chain cannot be
installed silently, so this adapter's job is to *tell the truth* about readiness
and refuse to pretend.

Every case becomes BLOCKED with the exact checklist, never PASS.
"""

from __future__ import annotations

import socket
import shutil

PORT = 9420
GUIDE = (
    "微信开发者工具 → 设置 → 安全设置 → 打开「服务端口」(9420)。"
    "注意：HBuilderX 不提供 9420；IDE 已在运行时首次 auto 可能不生效，重试一次。"
)
NODE_PKG = "npm i -D miniprogram-automator"


class MiniprogramAdapter:
    target = "mp-wechat"

    @staticmethod
    def port_open(timeout: float = 0.4) -> bool:
        try:
            with socket.create_connection(("127.0.0.1", PORT), timeout=timeout):
                return True
        except OSError:
            return False

    @staticmethod
    def automator_installed() -> bool:
        return shutil.which("miniprogram-automator") is not None

    @classmethod
    def available(cls) -> tuple[bool, str]:
        if not cls.port_open():
            return False, f"9420 端口未开放。{GUIDE}"
        if not cls.automator_installed():
            return False, f"9420 已开放，但未安装 miniprogram-automator（{NODE_PKG}）"
        return True, "9420 已开放且 automator 可用"

    @classmethod
    def run_cases(cls, cases: list[dict], base_url: str = "") -> list[dict]:
        available, reason = cls.available()
        if available:
            # Even with the toolchain present, driving is delegated to the Node bridge
            # in v0.6; refusing here is better than a half-working run.
            reason = "9420 与 automator 就绪，执行桥接在 v0.6 提供"

        return [
            {
                "case_id": case.get("id", "?"),
                "title": case.get("title", ""),
                "target": "mp-wechat",
                "source_point": case.get("source_point"),
                "verdict": "BLOCKED",
                "reason": reason,
                "evidence": [],
                "checklist": [
                    "确认微信开发者工具已启动",
                    "设置 → 安全 → 开启服务端口 9420",
                    f"安装自动化依赖：{NODE_PKG}",
                ],
            }
            for case in cases
        ]
