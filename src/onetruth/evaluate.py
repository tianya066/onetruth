"""Self-evaluation: the checks a contributor must not break.

Run with `ott eval`. Exits non-zero when any check fails, so it can be used as a
gate in CI exactly like tests.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .casegen import template
from .prompts import load_registry, prompt_path
from .store import meta_dir

ROOT = Path(__file__).resolve().parents[2]
DOCS = (
    "README.md",
    "CHANGELOG.md",
    "ROADMAP.md",
    "CONTRIBUTING.md",
    "docs/PRD.md",
    "docs/ADR.md",
    "docs/DATA_MODEL.md",
    "docs/VERSIONING.md",
    "docs/SECURITY_TESTING.md",
    "docs/DEPLOYMENT.md",
    "docs/MULTI_TARGET.md",
    "docs/DB_ASSERTIONS.md",
    "docs/ACCESSIBILITY.md",
    "docs/AI_CAPABILITIES.md",
    "docs/MINIPROGRAM.md",
    "docs/PERFORMANCE.md",
    "docs/UNIFIED_CASES.md",
    "docs/CHAINS.md",
    "docs/TEAM_SERVER.md",
    "docs/RUNS.md",
    "docs/CI_TEMPLATES.md",
    "docs/RELEASE_NOTES.md",
    "docs/HOMEPAGE.md",
    "docs/INDEX.md",
    "docs/assets/logo.svg",
    "docs/assets/architecture.svg",
)


@dataclass
class Result:
    name: str
    ok: bool
    detail: str


def in_repository() -> bool:
    """Docs and skills only exist in a checkout, not in an installed wheel."""
    return (ROOT / "pyproject.toml").is_file() and (ROOT / "skills").is_dir()


def _skills_dir() -> Path:
    for base in (ROOT / "skills", Path.cwd() / "skills"):
        if base.is_dir():
            return base
    return ROOT / "skills"


def check_docs() -> Result:
    if not in_repository():
        return Result("docs", True, "已安装模式：仓库级文档检查跳过")
    missing = [rel for rel in DOCS if not (ROOT / rel).is_file()]
    if missing:
        return Result("docs", False, "缺少：" + ", ".join(missing))
    return Result("docs", True, f"{len(DOCS)} 份文档齐全")


def check_prompts() -> Result:
    registry = load_registry()
    entries = registry.get("prompts") or []
    if not entries:
        return Result("prompts", False, "registry 为空")
    problems: list[str] = []
    for entry in entries:
        pid = entry.get("id", "<unnamed>")
        version = entry.get("version")
        if not version:
            problems.append(f"{pid} 缺少 version")
        path = prompt_path(pid, version)
        if path is None:
            problems.append(f"{pid} v{version} 找不到文件")
            continue
        text = path.read_text(encoding="utf-8")
        if len(text.strip()) < 40:
            problems.append(f"{pid} 内容过短")
        if "硬规则" not in text and "护栏" not in text:
            problems.append(f"{pid} 缺少硬规则/护栏段落")
        if not entry.get("output") or entry["output"] != "json":
            problems.append(f"{pid} 未声明 output=json")
    if problems:
        return Result("prompts", False, "；".join(problems))
    return Result("prompts", True, f"{len(entries)} 个提示词通过结构检查")


def check_casegen() -> Result:
    points = [
        {"id": "REQ-01", "title": "创建资源", "type": "functional", "anchor": {"line": 1}},
        {"id": "REQ-02", "title": "越界参数应拒绝", "type": "boundary", "anchor": {"line": 2}},
        {"id": "REQ-03", "title": "无权限时应拒绝", "type": "permission", "anchor": {"line": 3}},
    ]
    draft = template.generate(points, [], "standard")
    problems = []
    if not draft["cases"]:
        problems.append("没有生成任何用例")
    for case in draft["cases"]:
        if not case.get("source_point"):
            problems.append(f"{case['id']} 缺 source_point")
        if not case.get("assertions"):
            problems.append(f"{case['id']} 缺断言")
        if case.get("write") and not case.get("readback"):
            problems.append(f"{case['id']} 写操作缺 readback")
        if case.get("needs_review") is not True:
            problems.append(f"{case['id']} 未标记 needs_review")
    if problems:
        return Result("casegen", False, "；".join(problems[:5]))
    return Result("casegen", True, f"{len(draft['cases'])} 条用例满足不变式")


def check_skills() -> Result:
    if not in_repository():
        return Result("skills", True, "已安装模式：skill 目录检查跳过")
    base = _skills_dir()
    files = sorted(base.glob("*/SKILL.md"))
    if not files:
        return Result("skills", False, "没有找到任何 SKILL.md")
    problems = []
    for path in files:
        text = path.read_text(encoding="utf-8")
        if not text.startswith("---"):
            problems.append(f"{path.parent.name} 缺 frontmatter")
        for required in ("name:", "description:"):
            if required not in text.split("---")[1] if text.startswith("---") else True:
                problems.append(f"{path.parent.name} 缺 {required}")
        if "护栏" not in text:
            problems.append(f"{path.parent.name} 缺护栏段落")
    if problems:
        return Result("skills", False, "；".join(problems[:5]))
    return Result("skills", True, f"{len(files)} 个 skill 结构完整")


def check_prompt_guards() -> Result:
    """AI-facing prompts must forbid inventing rules and claiming verdicts."""
    banned_ok = ("禁止", "不许", "不得")
    triage = prompt_path("triage", "1")
    planner = prompt_path("agent_plan", "1")
    problems = []
    for name, path, must_warn in (
        ("triage", triage, "PASS"),
        ("agent_plan", planner, "通过"),
    ):
        if path is None:
            problems.append(f"{name} 文件缺失")
            continue
        text = path.read_text(encoding="utf-8")
        if not any(word in text for word in banned_ok):
            problems.append(f"{name} 没有禁止性约束")
        if must_warn not in text:
            problems.append(f"{name} 未提及不得判定 {must_warn}")
    if problems:
        return Result("guards", False, "；".join(problems))
    return Result("guards", True, "提示词包含判定禁令")


def check_project_state(root: Path | None = None) -> Result:
    if root is None:
        return Result("state", True, "未在项目内，跳过")
    meta = meta_dir(root)
    if not meta.is_dir():
        return Result("state", True, "项目尚未初始化，跳过")
    cases = meta / "cases" / "cases.json"
    if not cases.is_file():
        return Result("state", True, "尚无用例，跳过")
    data = json.loads(cases.read_text(encoding="utf-8"))
    missing = [c["id"] for c in data.get("cases", []) if not c.get("source_point")]
    if missing:
        return Result("state", False, "无用例来源：" + ", ".join(missing[:5]))
    return Result("state", True, f"{len(data.get('cases', []))} 条用例均有来源")


LINK = re.compile(r"\[[^\]]*\]\(([^)]+)\)")


def check_doc_links() -> Result:
    """Every relative link in README/docs must point at a file that exists.

    Broken links are the cheapest way for a README to look abandoned.
    """
    if not in_repository():
        return Result("links", True, "已安装模式：链接检查跳过")

    broken: list[str] = []
    checked = 0
    targets = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
    for path in targets:
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        for raw in LINK.findall(text):
            link = raw.strip().split("#")[0].strip()
            if not link or link.startswith(("http://", "https://", "mailto:")):
                continue
            checked += 1
            candidate = (path.parent / link).resolve()
            if not candidate.exists():
                broken.append(f"{path.relative_to(ROOT)} → {link}")

    if broken:
        return Result("links", False, "断链：" + "；".join(broken[:6]))
    return Result("links", True, f"{checked} 个相对链接全部有效")


VERSION_ROW = re.compile(r"^\|\s*(\d+\.\d+\.\d+)\s*\|", re.MULTILINE)
README_COUNT = re.compile(r"\*\*([一二三四五六七八九十百零\d]+)个版本的对外说明\*\*")


def check_release_count() -> Result:
    """The 'N 个版本' claim in README must match the release-notes table.

    A stale count is the cheapest way for a README to look abandoned, and it is
    trivially checkable.
    """
    if not in_repository():
        return Result("vcount", True, "已安装模式：版本数检查跳过")

    notes = ROOT / "docs" / "RELEASE_NOTES.md"
    readme = ROOT / "README.md"
    if not notes.is_file() or not readme.is_file():
        return Result("vcount", True, "缺少文件，跳过")

    actual = len(VERSION_ROW.findall(notes.read_text(encoding="utf-8")))
    match = README_COUNT.search(readme.read_text(encoding="utf-8"))
    if not match:
        return Result("vcount", True, "README 未声明版本数")

    claimed = _cn_number(match.group(1))
    if claimed != actual:
        return Result(
            "vcount", False,
            f"README 写「{match.group(1)}个版本」，RELEASE_NOTES 实际 {actual} 行",
        )
    return Result("vcount", True, f"版本数一致：{actual}")


def _cn_number(text: str) -> int:
    digits = {"零": 0, "一": 1, "二": 2, "三": 3, "四": 4,
              "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
    if text.isdigit():
        return int(text)
    if text == "十":
        return 10
    if "十" in text:
        left, _, right = text.partition("十")
        tens = digits.get(left, 1) if left else 1
        ones = digits.get(right, 0) if right else 0
        return tens * 10 + ones
    return digits.get(text, -1)


def run_all(root: Path | None = None) -> list[Result]:
    return [
        check_docs(),
        check_doc_links(),
        check_release_count(),
        check_prompts(),
        check_casegen(),
        check_skills(),
        check_prompt_guards(),
        check_project_state(root),
    ]
