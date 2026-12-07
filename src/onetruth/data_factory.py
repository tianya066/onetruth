"""Synthetic test data generation.

Two hard rules:
  * never emit real personal data - everything is generated, and emails/phones
    use reserved example domains and ranges (`@example.com`, `+86 138 0000 xxxx`);
  * every value is reproducible from a seed, so a failing test can be replayed.

Generators are deterministic; a model (if configured) may propose extra edge
cases, but they are marked as suggestions and never silently added to fixtures.
"""

from __future__ import annotations

import json
import random
import string
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

RESERVED_DOMAINS = ("example.com", "example.org", "example.net")


@dataclass
class FieldSpec:
    name: str
    type: str = "string"
    min_length: int = 0
    max_length: int = 64
    enum: list | None = None
    required: bool = True

    @classmethod
    def from_dict(cls, data: dict) -> "FieldSpec":
        return cls(
            name=data.get("name", "field"),
            type=data.get("type", "string"),
            min_length=int(data.get("min_length", 0)),
            max_length=int(data.get("max_length", 64)),
            enum=data.get("enum"),
            required=bool(data.get("required", True)),
        )


@dataclass
class Row:
    values: dict
    tag: str
    note: str = ""
    needs_review: bool = True

    def as_dict(self) -> dict:
        return {"values": self.values, "tag": self.tag,
                "note": self.note, "needs_review": self.needs_review}


def _rng(seed: int) -> random.Random:
    return random.Random(seed)


def _string(rng: random.Random, spec: FieldSpec) -> str:
    length = rng.randint(max(1, spec.min_length), max(spec.min_length, min(spec.max_length, 24)))
    return "".join(rng.choice(string.ascii_lowercase) for _ in range(length))


def _email(rng: random.Random) -> str:
    local = "".join(rng.choice(string.ascii_lowercase + string.digits) for _ in range(8))
    return f"{local}@{rng.choice(RESERVED_DOMAINS)}"


def _phone(rng: random.Random) -> str:
    # Reserved test range: 138 0000 0000 - 138 0000 9999
    return f"1380000{rng.randint(0, 9999):04d}"


def _id_card(rng: random.Random) -> str:
    # NOT a valid ID: it is a shape-only placeholder in a reserved prefix.
    return "TEST" + "".join(rng.choice(string.digits) for _ in range(14))


def _value(rng: random.Random, spec: FieldSpec):
    if spec.enum:
        return rng.choice(spec.enum)
    kind = spec.type.lower()
    if kind in ("int", "integer", "number"):
        return rng.randint(0, 1000)
    if kind == "bool":
        return rng.choice([True, False])
    if kind == "email":
        return _email(rng)
    if kind == "phone":
        return _phone(rng)
    if kind in ("id_card", "idcard"):
        return _id_card(rng)
    if kind == "uuid":
        return str(uuid.UUID(int=rng.getrandbits(128)))
    if kind == "datetime":
        base = datetime(2026, 1, 1) + timedelta(days=rng.randint(0, 365))
        return base.strftime("%Y-%m-%dT%H:%M:%S")
    return _string(rng, spec)


def generate(specs: list[FieldSpec], count: int = 5, seed: int = 42) -> dict:
    """Produce normal rows plus one boundary row per field."""
    rng = _rng(seed)
    rows: list[Row] = []

    for index in range(count):
        values = {}
        for spec in specs:
            values[spec.name] = _value(rng, spec)
        rows.append(Row(values=values, tag="normal", note=f"第 {index + 1} 条正常数据"))

    # Boundary rows: each isolates one edge so a failure points at one field.
    for spec in specs:
        if spec.type.lower() not in ("string", "text", ""):
            continue
        for tag, text, note in (
            ("boundary-min", "", "空串：最小长度边界"),
            ("boundary-max", "x" * min(max(spec.max_length, 1), 200), "最大长度边界"),
            ("unicode", "中文测试🎯", "Unicode 与 emoji"),
            ("whitespace", "   ", "纯空格"),
            ("sql-ish", "' OR '1'='1", "SQL 注入形状（仅作为输入值，不执行）"),
            ("html-ish", "<script>alert(1)</script>", "XSS 形状（仅作为输入值）"),
        ):
            values = {s.name: _value(rng, s) for s in specs}
            values[spec.name] = text
            rows.append(
                Row(values=values, tag=tag, note=f"{spec.name}：{note}")
            )

    if not any(spec.required for spec in specs):
        rows.append(Row(values={}, tag="empty-payload", note="缺少所有必填字段"))

    return {
        "seed": seed,
        "fields": [spec.__dict__ for spec in specs],
        "rows": [row.as_dict() for row in rows],
        "count": len(rows),
        "notice": (
            "全部为合成数据：邮箱使用 example.com 保留域，手机号使用 1380000xxxx 测试段，"
            "证件号为 TEST 前缀形状占位。可直接用于测试环境，不得当作真实身份。"
        ),
    }


def render(result: dict) -> str:
    lines = [f"测试数据构造：{result['count']} 条（seed={result['seed']}）", ""]
    lines.append("| 标签 | 说明 |")
    lines.append("|---|---|")
    for row in result["rows"]:
        note = row["note"].replace("|", "/")
        lines.append(f"| {row['tag']} | {note} |")
    lines.append("")
    lines.append(result["notice"])
    lines.append("")
    lines.append("> 所有行都标了 needs_review=true：先生成草稿，再进 fixture。")
    return "\n".join(lines)
