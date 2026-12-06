"""Prompt assets and their registry.

Prompts are versioned files, not loose strings. The registry declares each one's
version, tier and output contract so a change can be reviewed as a diff.
"""

from __future__ import annotations

import json
from pathlib import Path

PROMPT_DIR = Path(__file__).parent


def load_registry() -> dict:
    path = PROMPT_DIR / "registry.json"
    if not path.is_file():
        return {"prompts": []}
    return json.loads(path.read_text(encoding="utf-8"))


def prompt_path(prompt_id: str, version: str | int | None) -> Path | None:
    if version is None:
        return None
    candidate = PROMPT_DIR / prompt_id
    for name in (f"v{version}.md", f"{prompt_id}.md"):
        path = candidate / name
        if path.is_file():
            return path
    # legacy layout: <prompt_id>.md directly under prompts/
    legacy = PROMPT_DIR / f"{prompt_id}.md"
    return legacy if legacy.is_file() else None


def load(prompt_id: str, version: str | int | None = None) -> str:
    path = prompt_path(prompt_id, version)
    if path is None:
        raise FileNotFoundError(f"prompt not found: {prompt_id} v{version}")
    return path.read_text(encoding="utf-8")
