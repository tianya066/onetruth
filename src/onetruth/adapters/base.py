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
    from .db import DBAdapter
    from .h5 import H5Adapter
    from .miniprogram import MiniprogramAdapter
    from .perf import available as perf_available
    from .web import WebAdapter
    from .appium import capability as app_capability

    caps = [
        Capability("api", "HTTP 接口", True, "标准库 httpx 等价实现", ""),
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

    h5_available, h5_reason = H5Adapter.available()
    caps.append(Capability("h5", "移动端 H5（触屏/视口）", h5_available, h5_reason,
                           "pip install playwright && playwright install chromium"))

    # `ott caps` reports the first real blocker in order: Appium binary ->
    # Appium server -> adb -> driver -> device. Do not rewrite that reason here:
    # doing so used to hide "server not running" behind a bogus "adb missing"
    # when the user had configured ONETRUTH_ADB_PATH.
    app_android, app_android_reason = app_capability("Android", server_url="http://127.0.0.1:4723")
    caps.append(Capability("app-android", "原生 Android APP", app_android, app_android_reason,
                            "winget install Google.PlatformTools; npm i -g appium; "
                            "appium driver install uiautomator2"))
    app_ios, app_ios_reason = app_capability("iOS", server_url="http://127.0.0.1:4723")
    caps.append(Capability("app-ios", "原生 iOS APP", app_ios, app_ios_reason,
                            "macOS + Xcode + Appium XCUITest driver"))

    db_available, db_reason = DBAdapter.available("sqlite:///demo.db")
    caps.append(Capability("db", "数据库只读断言（SQLite）", db_available, db_reason, ""))

    mp_available, mp_reason = MiniprogramAdapter().available()
    caps.append(Capability("mp-wechat", "微信小程序（wechatide Skills）", mp_available, mp_reason,
                           "安装 Nightly 开发者工具后执行 wechatide 导出 Skill"))

    perf_ok, perf_reason = perf_available()
    caps.append(Capability("perf", "性能（k6）", perf_ok, perf_reason,
                           "winget install k6.k6 / brew install k6 / snap install k6"))
    return caps


def render_matrix(caps: list[Capability]) -> str:
    lines = ["目标端能力矩阵", "", "| 端 | 名称 | 可用 | 说明 |", "|---|---|---|---|"]
    for cap in caps:
        mark = "✅" if cap.available else "⬜"
        lines.append(f"| {cap.target} | {cap.name} | {mark} | {cap.reason} |")
    lines.append("")
    lines.append("缺失项不阻止其他端执行；相关用例会记 NOT_RUN 并写明原因。")
    return "\n".join(lines)
