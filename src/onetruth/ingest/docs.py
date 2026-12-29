"""Ingest requirement documents: md / txt / docx.

Every extracted point keeps an anchor (source id, section, line) so a report can
walk back to the exact clause.
"""

from __future__ import annotations

import html
import re
import zipfile
from pathlib import Path

from ..store import sha256_file

TYPE_HINTS = (
    ("exception", ("异常", "失败", "错误", "拒绝", "不可", "禁止", "invalid", "error")),
    ("boundary", ("上限", "下限", "最多", "最少", "超过", "不足", "边界", "长度", "limit")),
    ("permission", ("权限", "角色", "授权", "越权", "只有", "仅")),
    ("concurrency", ("并发", "同时", "重复提交", "竞态", "幂等")),
    ("data-consistency", ("一致", "对账", "回滚", "同步", "统计", "汇总")),
)


def _infer_type(text: str) -> str:
    low = text.lower()
    for kind, words in TYPE_HINTS:
        if any(w in low for w in words):
            return kind
    return "functional"


def _read_docx(path: Path) -> list[str]:
    with zipfile.ZipFile(path) as zf:
        xml = zf.read("word/document.xml").decode("utf-8", errors="replace")
    paragraphs = re.findall(r"<w:p[ >].*?</w:p>", xml, re.DOTALL)
    lines = []
    for para in paragraphs:
        parts = re.findall(r"<w:t[^>]*>(.*?)</w:t>", para, re.DOTALL)
        text = html.unescape("".join(parts)).strip()
        lines.append(text)
    return lines


def _sections_from_lines(lines: list[str]) -> list[dict]:
    sections: list[dict] = []
    current = {"title": "", "line": 1, "body": []}
    heading_found = False

    def flush():
        body = "\n".join(x for x in current["body"] if x.strip()).strip()
        if body or current["title"]:
            sections.append(
                {"title": current["title"], "line": current["line"], "text": body}
            )

    for idx, raw in enumerate(lines, start=1):
        line = raw.rstrip()
        heading = re.match(r"^#{1,6}\s+(.*)$", line) or re.match(
            r"^\s*(\d+(?:\.\d+)*)[\.、]?\s+(\S.*)$", line
        )
        if heading:
            heading_found = True
            flush()
            title = heading.group(1) if line.lstrip().startswith("#") else heading.group(0).strip()
            current = {"title": title.strip(), "line": idx, "body": []}
        else:
            current["body"].append(line)
    flush()

    if not heading_found:
        # No headings anywhere: split on blank lines so each clause stays addressable.
        sections = []
        block, start = [], 1
        for idx, raw in enumerate(lines, start=1):
            if raw.strip():
                if not block:
                    start = idx
                block.append(raw.strip())
            elif block:
                sections.append({"title": "", "line": start, "text": " ".join(block)})
                block = []
        if block:
            sections.append({"title": "", "line": start, "text": " ".join(block)})
    return sections


def read_document(path: Path) -> dict:
    path = Path(path).resolve()
    if not path.is_file():
        raise SystemExit(f"文件不存在: {path}")
    suffix = path.suffix.lower()
    if suffix == ".docx":
        lines = _read_docx(path)
    elif suffix in (".md", ".markdown", ".txt"):
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    else:
        raise SystemExit(f"暂不支持 {suffix}；请提供 .md / .txt / .docx")

    source_id = f"doc-{sha256_file(path)[:8]}"
    return {
        "source_id": source_id,
        "kind": suffix.lstrip("."),
        "path": str(path),
        "sha256": sha256_file(path),
        "sections": _sections_from_lines(lines),
    }


def extract_points(doc: dict) -> list[dict]:
    points: list[dict] = []
    for idx, sec in enumerate(doc["sections"], start=1):
        text = (sec.get("text") or "").strip()
        if not text:
            continue
        title = sec.get("title") or text.split("。")[0][:40]
        points.append(
            {
                "id": f"REQ-{idx:02d}",
                "title": title.strip(),
                "type": _infer_type(text),
                "source_id": doc["source_id"],
                "anchor": {
                    "source": doc["source_id"],
                    "section": sec.get("title") or "(无标题)",
                    "line": sec.get("line", 1),
                },
                "quote": text[:120],
            }
        )
    return points
