"""共享辅助函数（环境、摘要、打开文件/URL）。

由 cli.py 拆分而来，行为与拆分前一致。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _env(args) -> dict:
    env = dict(os.environ)
    for key in args.env or []:
        if "=" in key:
            k, v = key.split("=", 1)
            env[k] = v
    return env

def _summary_line(summary: dict) -> str:
    counts = summary["counts"]
    parts = [f"{k}={v}" for k, v in counts.items() if v]
    return (
        f"运行 {summary['run_id']} 完成："
        + "，".join(parts)
        + f"；通过率 {summary['pass_rate']}（{summary['total']} 条）"
    )

def _open(path: Path) -> None:
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            os.system(f'open "{path}"')
        else:
            os.system(f'xdg-open "{path}"')
    except OSError:
        pass  # 打开浏览器/文件失败不影响报告本身已生成

def _open_url(url: str) -> None:
    try:
        if sys.platform.startswith("win"):
            os.startfile(url)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            os.system(f'open "{url}"')
        else:
            os.system(f'xdg-open "{url}"')
    except OSError:
        pass  # 打开浏览器/文件失败不影响报告本身已生成
