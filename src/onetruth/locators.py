"""Locator DSL: an ordered chain of strategies, degrading only as far as allowed.

Order: testid -> role+name -> text -> css -> visual -> coordinate.

Two rules the chain enforces rather than documents:
  * the level that actually matched is always reported, so self-healing never
    happens silently;
  * a write operation may never degrade to coordinates - clicking the wrong
    button is not recoverable, so it stops at visual and reports BLOCKED.
"""

from __future__ import annotations

from dataclasses import dataclass, field

LEVELS = ("testid", "role", "text", "css", "visual", "coordinate")
WRITE_MAX_LEVEL = "visual"


@dataclass
class Locator:
    testid: str | None = None
    role: str | None = None
    name: str | None = None
    text: str | None = None
    css: str | None = None
    visual: str | None = None
    x: int | None = None
    y: int | None = None
    write: bool = False

    @classmethod
    def from_dict(cls, data: dict) -> "Locator":
        return cls(
            testid=data.get("testid"),
            role=data.get("role"),
            name=data.get("name"),
            text=data.get("text"),
            css=data.get("css"),
            visual=data.get("visual"),
            x=data.get("x"),
            y=data.get("y"),
            write=bool(data.get("write")),
        )

    def levels(self) -> list[str]:
        """Levels this locator can attempt, in order, capped by the write rule."""
        chain: list[str] = []
        if self.testid:
            chain.append("testid")
        if self.role:
            chain.append("role")
        if self.text:
            chain.append("text")
        if self.css:
            chain.append("css")
        if self.visual:
            chain.append("visual")
        if self.x is not None and self.y is not None:
            chain.append("coordinate")
        if self.write:
            chain = [lv for lv in chain if lv != "coordinate"]
        return chain

    def is_write_blocked(self) -> bool:
        """A write whose only remaining option is coordinates must not run."""
        available = self.levels()
        if not self.write:
            return False
        if available:
            return False
        return self.x is not None and self.y is not None


@dataclass
class Resolution:
    ok: bool
    level: str | None
    degraded: bool
    skipped: list[str] = field(default_factory=list)
    reason: str = ""
    node: object | None = None

    def as_dict(self) -> dict:
        return {
            "ok": self.ok,
            "level": self.level,
            "degraded": self.degraded,
            "skipped": self.skipped,
            "reason": self.reason,
        }


def resolve(locator: Locator, dom) -> Resolution:
    """Walk the chain against a parsed DOM; report exactly where it stopped."""
    chain = locator.levels()
    if not chain:
        return Resolution(
            ok=False,
            level=None,
            degraded=False,
            reason="定位器为空：没有 testid / role / text / css / visual / 坐标",
        )

    skipped: list[str] = []
    for level in chain:
        node = dom.find(level, locator)
        if node is not None:
            return Resolution(
                ok=True,
                level=level,
                degraded=bool(skipped),
                skipped=skipped,
                node=node,
            )
        skipped.append(level)

    if locator.is_write_blocked():
        return Resolution(
            ok=False,
            level=None,
            degraded=True,
            skipped=skipped,
            reason=(
                "写操作仅有坐标可用：按规则拒绝降级到坐标，"
                "请补 data-testid 或可访问性名称"
            ),
        )
    return Resolution(
        ok=False,
        level=None,
        degraded=True,
        skipped=skipped,
        reason="所有定位级别均未命中：" + " → ".join(chain),
    )
