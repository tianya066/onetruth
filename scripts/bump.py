"""Bump the version in one command and keep the changelog honest.

Usage:
    python scripts/bump.py patch|minor|major "short description"
    python scripts/bump.py 0.2.0 "custom version"

It edits pyproject.toml, moves `[Unreleased]` to the new version in CHANGELOG.md,
and prints the git commands to run. It never commits or tags by itself.
"""

from __future__ import annotations

import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = ROOT / "pyproject.toml"
CHANGELOG = ROOT / "CHANGELOG.md"
README = ROOT / "README.md"
README_EN = ROOT / "README.en.md"
RELEASE_NOTES = ROOT / "docs" / "RELEASE_NOTES.md"


def current_version() -> str:
    text = PYPROJECT.read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M)
    if not match:
        raise SystemExit("pyproject.toml 里找不到 version")
    return match.group(1)


def bump(version: str, kind: str) -> str:
    major, minor, patch = (int(x) for x in version.split("."))
    if kind == "major":
        return f"{major + 1}.0.0"
    if kind == "minor":
        return f"{major}.{minor + 1}.0"
    if kind == "patch":
        return f"{major}.{minor}.{patch + 1}"
    if re.fullmatch(r"\d+\.\d+\.\d+", kind):
        return kind
    raise SystemExit(f"无法识别的版本参数：{kind}")


def write_version(new: str) -> None:
    text = PYPROJECT.read_text(encoding="utf-8")
    text = re.sub(r'^version\s*=\s*"[^"]+"', f'version = "{new}"', text, count=1, flags=re.M)
    PYPROJECT.write_text(text, encoding="utf-8")


def promote_changelog(new: str, note: str) -> None:
    if not CHANGELOG.is_file():
        return
    text = CHANGELOG.read_text(encoding="utf-8")
    today = date.today().isoformat()
    text = text.replace("## [Unreleased]", f"## [Unreleased]\n\n## [{new}] - {today}\n\n### Changed\n- {note}", 1)
    CHANGELOG.write_text(text, encoding="utf-8")


def update_readme_badge(new: str) -> bool:
    """Keep the version badge in sync; a stale badge is worse than none."""
    changed = False
    # Both language variants carry the badge; a stale one on the English page is
    # just as visible to a first-time visitor.
    for path in (README, README_EN):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        updated = re.sub(
            r"(img\.shields\.io/badge/version-)[0-9]+\.[0-9]+\.[0-9]+(-blue)",
            rf"\g<1>{new}\2",
            text,
        )
        if updated != text:
            path.write_text(updated, encoding="utf-8")
            changed = True
    return changed


def update_release_notes(new: str) -> bool:
    """Keep '当前最新：vX.Y.Z' honest in the user-facing release notes."""
    if not RELEASE_NOTES.is_file():
        return False
    text = RELEASE_NOTES.read_text(encoding="utf-8")
    updated = re.sub(
        r"(当前最新：\*\*v)[0-9]+\.[0-9]+\.[0-9]+(\*\*)",
        rf"\g<1>{new}\2",
        text,
    )
    if updated != text:
        RELEASE_NOTES.write_text(updated, encoding="utf-8")
        return True
    return False


VERSION_ROW = re.compile(r"^\|\s*(\d+\.\d+\.\d+)\s*\|", re.M)
README_COUNT = re.compile(r"\*\*[一二三四五六七八九十百零\d]+个版本的对外说明\*\*")
CN_DIGITS = "零一二三四五六七八九"


def chinese_number(n: int) -> str:
    if n < 10:
        return CN_DIGITS[n]
    if n == 10:
        return "十"
    if n < 20:
        return "十" + CN_DIGITS[n - 10]
    if n < 100:
        tens, ones = divmod(n, 10)
        return CN_DIGITS[tens] + "十" + (CN_DIGITS[ones] if ones else "")
    return str(n)


def update_readme_version_count() -> bool:
    """Keep 「N 个版本的对外说明」 in sync with the actual table row count."""
    if not (README.is_file() and RELEASE_NOTES.is_file()):
        return False
    rows = len(VERSION_ROW.findall(RELEASE_NOTES.read_text(encoding="utf-8")))
    if not rows:
        return False
    text = README.read_text(encoding="utf-8")
    updated = README_COUNT.sub(f"**{chinese_number(rows)}个版本的对外说明**", text)
    if updated != text:
        README.write_text(updated, encoding="utf-8")
        return True
    return False


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    kind, note = sys.argv[1], sys.argv[2]
    old = current_version()
    new = bump(old, kind)
    write_version(new)
    promote_changelog(new, note)
    badge_updated = update_readme_badge(new)
    notes_updated = update_release_notes(new)
    count_updated = update_readme_version_count()

    print(f"版本：{old} -> {new}")
    if badge_updated:
        print("README 版本徽章已同步")
    if notes_updated:
        print("RELEASE_NOTES 版本号已同步")
    if count_updated:
        print("README 版本数已同步")
    print("")
    print("下一步（手动确认后执行）：")
    print("  git add -A")
    print(f'  git commit -m "chore(release): v{new} - {note}"')
    print(f"  git tag -a v{new} -m \"v{new}\"")
    print("  git push && git push --tags")
    print("")
    print("推送 tag 后，release.yml 会跑测试、打包并发布 Release。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
