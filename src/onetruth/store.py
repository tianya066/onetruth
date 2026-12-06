"""Project layout, JSON IO and identity helpers."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
from pathlib import Path

PROJECT_DIR = ".onetruth"
SUBDIRS = ("sources", "parsed", "points", "cases", "runs", "reports", "evidence")


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def init_project(root: Path, name: str) -> Path:
    root = Path(root).resolve()
    meta = root / PROJECT_DIR
    ensure_dir(meta)
    for sub in SUBDIRS:
        ensure_dir(meta / sub)
    project_file = meta / "project.json"
    if not project_file.exists():
        write_json(
            project_file,
            {
                "name": name,
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "schema": 1,
            },
        )
    return meta


def find_project(start: Path | None = None) -> Path | None:
    cur = Path(start or Path.cwd()).resolve()
    for candidate in (cur, *cur.parents):
        if (candidate / PROJECT_DIR / "project.json").is_file():
            return candidate
    return None


def project_root(required: bool = True) -> Path:
    root = find_project()
    if root is None and required:
        raise SystemExit(
            "当前目录不在 OTT 项目内。先执行 `ott init demo`，或在项目根目录运行。"
        )
    return root or Path.cwd()


def meta_dir(root: Path | None = None) -> Path:
    return (root or project_root()) / PROJECT_DIR


def write_json(path: Path, data) -> None:
    ensure_dir(Path(path).parent)
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def read_json(path: Path, default=None):
    p = Path(path)
    if not p.is_file():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def new_id(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(4)}"


def new_run_id() -> str:
    return time.strftime("%Y%m%dT%H%M%S") + "-" + secrets.token_hex(2)
