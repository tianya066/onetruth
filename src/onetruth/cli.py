"""ONE TRUTH command line: ott.

薄分发层：子命令实现位于 cli_commands 包（core/quality/targets/insight/platform），
本模块只负责参数解析与分发，保持 `ott` 入口和所有子命令行为不变。
"""

from __future__ import annotations

import argparse
import sys

from . import __version__
from . import doctor as doctor_mod
from .cli_commands import (
    cmd_a11y,
    cmd_app,
    cmd_caps,
    cmd_casegen,
    cmd_chain,
    cmd_compile,
    cmd_data,
    cmd_db,
    cmd_diff,
    cmd_do,
    cmd_eval,
    cmd_ingest,
    cmd_init,
    cmd_locator,
    cmd_logs,
    cmd_mp,
    cmd_perf,
    cmd_predict,
    cmd_regress,
    cmd_report,
    cmd_review,
    cmd_run,
    cmd_run_h5,
    cmd_run_unified,
    cmd_run_web,
    cmd_secure,
    cmd_serve,
    cmd_site,
    cmd_skillopt,
    cmd_status,
    cmd_trace,
)


def build_parser() -> argparse.ArgumentParser:
    from .unified import TARGETS as UNIFIED_TARGETS

    parser = argparse.ArgumentParser(
        prog="ott",
        description="ONE TRUTH - 不接受没有证据的通过。",
    )
    parser.add_argument("--version", action="version", version=f"ott {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("doctor", help="环境体检")
    p.add_argument("--strict", action="store_true", help="有阻断项则非零退出")
    p.add_argument("--json", action="store_true", help="机器可读输出")
    p.set_defaults(func=lambda a: doctor_mod.run(a.strict, a.json))

    p = sub.add_parser("init", help="初始化项目")
    p.add_argument("name", nargs="?", default="demo", help="项目名，demo 表示生成示例")
    p.add_argument("--path", default=None)
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("ingest", help="摄取需求文档或 OpenAPI")
    p.add_argument("paths", nargs="+")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("casegen", help="生成用例草稿")
    p.add_argument("--depth", choices=("lite", "standard", "full"), default="standard")
    p.add_argument("--accept", action="store_true", help="评审确认后入库")
    p.set_defaults(func=cmd_casegen)

    p = sub.add_parser("run", help="执行用例")
    p.add_argument("--demo", action="store_true", help="启动内置示例服务")
    p.add_argument("--base-url", default=None)
    p.add_argument("--env", nargs="*", default=[], help="KEY=VALUE 注入")
    p.add_argument("--open", action="store_true", help="跑完打开报告")
    p.add_argument("--workers", type=int, default=1,
                   help="并发度（只并行读用例；写用例始终串行）")
    p.add_argument(
        "--expect-fail",
        action="store_true",
        help="用例失败也返回 0（示例/CI 用：失败是被测对象，不是构建错误）",
    )
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("report", help="从台账渲染报告")
    p.add_argument("--print", action="store_true")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("trace", help="追溯链检查")
    p.set_defaults(func=cmd_trace)

    p = sub.add_parser("do", help="用一句话驱动整条流程（AI 可选）")
    p.add_argument("goal", help="例如：跑一次冒烟并告诉我能不能上线")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--base-url", default=None)
    p.add_argument("--max-steps", type=int, default=8)
    p.add_argument("--no-ai", action="store_true", help="强制规则模式")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_do)

    p = sub.add_parser("secure", help="安全测试（必须声明授权范围）")
    p.add_argument("--target", default=None, help="被测地址，例如 http://127.0.0.1:8080")
    p.add_argument("--scope", default=None, help="授权范围文件（JSON）")
    p.add_argument("--demo", action="store_true", help="扫描内置的不安全示例服务")
    p.add_argument(
        "--fail-on",
        choices=("none", "critical", "high"),
        default="none",
        help="达到该严重度时非零退出（CI 用）",
    )
    p.set_defaults(func=cmd_secure)

    p = sub.add_parser("status", help="一屏看项目状态")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("eval", help="自检：文档/提示词/用例不变式/skill 结构")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_eval)

    p = sub.add_parser("caps", help="目标端能力矩阵")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_caps)

    p = sub.add_parser("locator", help="定位器降级链验证（离线，无需浏览器）")
    p.add_argument("--demo", action="store_true", help="用内置示例页验证")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_locator)

    p = sub.add_parser("web", help="Web 端用例执行（需要 Playwright）")
    p.add_argument("--demo", action="store_true", help="用内置示例页")
    p.set_defaults(func=cmd_run_web)

    p = sub.add_parser("h5", help="H5 端用例执行（移动视口 + 触屏）")
    p.add_argument("--demo", action="store_true", help="用内置示例页")
    p.add_argument("--device", choices=("iphone", "android", "tablet"), default="iphone")
    p.set_defaults(func=cmd_run_h5)

    p = sub.add_parser("mp", help="微信小程序运行前置检查（9420）")
    p.add_argument("--json", action="store_true")
    p.add_argument("--project", default=None, help="小程序项目目录（含 project.config.json）")
    p.set_defaults(func=cmd_mp)

    p = sub.add_parser("perf", help="性能测试（k6，可选）")
    p.add_argument("--demo", action="store_true", help="对内置示例服务压测")
    p.add_argument("--base-url", default=None)
    p.add_argument("--cases", default=None, help="性能用例 JSON")
    p.add_argument("--json", action="store_true")
    p.add_argument("--expect-fail", action="store_true")
    p.set_defaults(func=cmd_perf)

    p = sub.add_parser("db", help="数据库只读断言")
    p.add_argument("--demo", action="store_true", help="用内置示例库")
    p.add_argument("--dsn", default=None, help="sqlite:///path.db")
    p.add_argument("--cases", default=None, help="用例 JSON 文件")
    p.add_argument("--json", action="store_true")
    p.add_argument(
        "--expect-fail",
        action="store_true",
        help="断言失败也返回 0（示例/CI 用：失败是被测对象）",
    )
    p.set_defaults(func=cmd_db)

    p = sub.add_parser("a11y", help="可访问性静态检查")
    p.add_argument("--demo", action="store_true", help="用内置示例页")
    p.add_argument("--file", default=None, help="本地 HTML 文件")
    p.add_argument("--url", default=None, help="浏览器审计（真实渲染 + 对比度 + axe）")
    p.add_argument("--wait", type=int, default=500, help="页面等待毫秒")
    p.add_argument("--json", action="store_true")
    p.add_argument("--strict", action="store_true", help="有 high 级问题时非零退出")
    p.set_defaults(func=cmd_a11y)

    p = sub.add_parser("predict", help="缺陷风险预测（基于历史运行，可解释）")
    p.add_argument("--top", type=int, default=10)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_predict)

    p = sub.add_parser("logs", help="日志智能分析（模板聚类 + 异常检测）")
    p.add_argument("file")
    p.add_argument("--baseline", default=None, help="基线日志，用于对比新出现与放大")
    p.add_argument("--json", action="store_true")
    p.add_argument("--strict", action="store_true", help="有 high 级异常则非零退出")
    p.set_defaults(func=cmd_logs)

    p = sub.add_parser("data", help="测试数据构造（确定性、可复现、合成数据）")
    p.add_argument("--spec", default=None, help="字段定义 JSON")
    p.add_argument("--count", type=int, default=5)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", default=None, help="写入文件")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_data)

    p = sub.add_parser("review", help="需求 / 测试计划 / 代码 diff 结构化评审")
    p.add_argument("file")
    p.add_argument("--kind", choices=("requirement", "plan", "code"), default=None)
    p.add_argument("--json", action="store_true")
    p.add_argument("--strict", action="store_true", help="有 high 级发现则非零退出")
    p.add_argument("--ai", action="store_true", help="让模型补充评审发现（标注为待确认）")
    p.set_defaults(func=cmd_review)

    p = sub.add_parser("regress", help="智能回归范围推荐")
    p.add_argument("--changed", nargs="+", default=[], help="变更文件路径")
    p.add_argument("--top-risk", type=int, default=5)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_regress)

    p = sub.add_parser("skillopt", help="SkillOpt：轨迹驱动 + 验证门控的提示词优化")
    p.add_argument("name", help="提示词名，如 triage / casegen / agent_plan")
    p.add_argument("--apply", action="store_true", help="采纳后写入 best_skill.md")
    p.add_argument("--no-ai", action="store_true", help="只评估，不生成候选")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_skillopt)

    p = sub.add_parser("site", help="生成静态文档站点（零依赖）")
    p.add_argument("--out", default="site", help="输出目录")
    p.add_argument("--open", action="store_true", help="生成后打开首页")
    p.set_defaults(func=cmd_site)

    p = sub.add_parser("compile", help="把统一用例编译成各端原生用例")
    p.add_argument("file", help="统一用例文件（JSON/YAML）")
    p.add_argument("--targets", nargs="*", default=None, choices=UNIFIED_TARGETS)
    p.add_argument("--out", default=None, help="输出编译结果 JSON")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_compile)

    p = sub.add_parser("run-unified", help="一份用例跨端执行，合并成一份台账")
    p.add_argument("file", help="统一用例文件（JSON/YAML）")
    p.add_argument("--targets", nargs="*", default=None, choices=UNIFIED_TARGETS)
    p.add_argument("--demo", action="store_true", help="用内置示例服务")
    p.add_argument("--base-url", default=None)
    p.add_argument("--project", default=None, help="小程序项目路径")
    p.add_argument("--dsn", default=None, help="数据库 DSN（缺省用内置示例库）")
    p.add_argument("--appium-url", default=None, help="Appium Server URL（默认 http://127.0.0.1:4723）")
    p.add_argument("--udid", default=None, help="选定的 Android device serial / iOS Simulator UDID")
    p.add_argument("--capture-trace", action="store_true",
                   help="为 Web/H5 保存 Playwright Trace（会包含页面快照；Trace 默认关闭）")
    p.add_argument("--open", action="store_true")
    p.add_argument("--expect-fail", action="store_true")
    p.set_defaults(func=cmd_run_unified)

    p = sub.add_parser("chain", help="跨端串联：一步的结果喂给下一步")
    p.add_argument("file", help="链路文件（JSON）")
    p.add_argument("--demo", action="store_true", help="用内置 API + 页面示例服务")
    p.add_argument("--base-url", default=None, help="API 服务地址")
    p.add_argument("--web-base", default=None, help="页面服务地址")
    p.add_argument("--dsn", default=None)
    p.add_argument("--project", default=None, help="小程序项目路径")
    p.add_argument("--json", action="store_true")
    p.add_argument("--expect-fail", action="store_true")
    p.set_defaults(func=cmd_chain)

    p = sub.add_parser("serve", help="团队报告服务（令牌权限 + 审计日志）")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8787)
    p.add_argument("--token", default=None, help="只读令牌")
    p.add_argument("--write-token", default=None, help="上报令牌")
    p.add_argument("--dsn", default=None, help="postgres://…（可选，缺 psycopg 回退文件存储）")
    p.add_argument("--allow-remote", action="store_true", help="允许绑定非回环地址")
    p.add_argument("--open", action="store_true")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("diff", help="对比两次运行：修了什么、坏了什么")
    p.add_argument("--base", default=None, help="基线运行号（默认上一次）")
    p.add_argument("--head", default=None, help="目标运行号（默认最近一次）")
    p.add_argument("--json", action="store_true")
    p.add_argument("--strict", action="store_true", help="有回归则非零退出（CI 用）")
    p.set_defaults(func=cmd_diff)

    p = sub.add_parser("app", help="APP 用例静态校验（不启动模拟器）")
    p.add_argument("file", help="统一用例文件（JSON/YAML）")
    p.add_argument("--targets", nargs="*", default=None,
                   choices=("app-android", "app-ios"))
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_app)

    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, OSError, ValueError):
                pass  # 终端不支持 reconfigure 时保持默认编码，不阻断 CLI
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except SystemExit as exc:
        return int(exc.code or 0)


if __name__ == "__main__":
    raise SystemExit(main())
