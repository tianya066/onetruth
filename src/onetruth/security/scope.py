"""Authorization scope for security checks.

Security testing without a declared scope is indistinguishable from an attack.
So the scanner refuses to run unless a scope file says this target is authorized,
the host is in the allowlist, and the window has not expired.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from ..store import read_json


class ScopeError(RuntimeError):
    """Raised when the target is not clearly in scope."""


@dataclass
class Scope:
    authorized: bool
    targets: list[str] = field(default_factory=list)
    environment: str = "test"
    note: str = ""
    expires: str | None = None
    max_requests: int = 200
    allow_write_probes: bool = False

    def covers(self, url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        if not host:
            return False
        for item in self.targets:
            item_host = (urlparse(item).hostname or item).lower()
            if item_host == host or (item_host.startswith("*.") and host.endswith(item_host[1:])):
                return True
        return False

    def expired(self, now: dt.date | None = None) -> bool:
        if not self.expires:
            return False
        try:
            deadline = dt.date.fromisoformat(self.expires)
        except ValueError:
            return True
        return (now or dt.date.today()) > deadline

    def is_local(self, url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        return host in ("127.0.0.1", "localhost", "::1")


def load_scope(path: Path | str | None) -> Scope:
    if not path:
        raise ScopeError(
            "缺少授权范围文件。安全测试必须先声明 scope（--scope scope.json）。\n"
            "格式见 docs/SECURITY_TESTING.md；本机示例可用 --demo 自动生成 scope。"
        )
    data = read_json(Path(path))
    if not data:
        raise ScopeError(f"scope 文件不存在或为空：{path}")
    scope = Scope(
        authorized=bool(data.get("authorized")),
        targets=list(data.get("targets") or []),
        environment=str(data.get("environment") or "test"),
        note=str(data.get("note") or ""),
        expires=data.get("expires"),
        max_requests=int(data.get("max_requests") or 200),
        allow_write_probes=bool(data.get("allow_write_probes")),
    )
    if not scope.authorized:
        raise ScopeError("scope.authorized 为 false：目标未获授权，拒绝执行安全测试。")
    if not scope.targets:
        raise ScopeError("scope.targets 为空：必须列出允许测试的目标。")
    if scope.expired():
        raise ScopeError(f"scope 已于 {scope.expires} 过期，请更新授权。")
    return scope


def require(scope: Scope, url: str) -> None:
    if not scope.covers(url):
        host = urlparse(url).hostname
        raise ScopeError(
            f"目标 {host} 不在授权范围（{', '.join(scope.targets)}）内，拒绝扫描。"
        )
    if scope.environment == "prod" and not scope.is_local(url):
        raise ScopeError(
            "scope.environment=prod：默认拒绝在生产环境跑主动探测。"
            "如确属授权演练，请显式改为 staging/test。"
        )
