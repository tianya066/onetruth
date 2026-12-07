"""Log analysis: template clustering + anomaly detection.

Deterministic and offline. The approach is the classic one: replace volatile
tokens with placeholders to get a template, then count per template per run.
A log that appears only in the latest run, or spikes relative to baseline, is
worth a human's attention.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

TS = re.compile(r"\d{4}[-/]\d{2}[-/]\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?")
UUID = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
HEX = re.compile(r"\b0x[0-9a-fA-F]+\b|\b[0-9a-fA-F]{16,}\b")
NUM = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w.])")
IP = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b")
LEVEL = re.compile(r"\b(TRACE|DEBUG|INFO|WARN|WARNING|ERROR|FATAL|CRITICAL)\b", re.I)

ERROR_WORDS = ("error", "exception", "failed", "failure", "fatal", "panic",
               "timeout", "refused", "denied", "traceback", "错误", "失败", "异常")


@dataclass
class Cluster:
    template: str
    count: int
    levels: Counter = field(default_factory=Counter)
    sample: str = ""
    first_line: int = 0

    @property
    def is_error(self) -> bool:
        if self.levels.get("ERROR") or self.levels.get("FATAL") or self.levels.get("CRITICAL"):
            return True
        low = self.template.lower()
        return any(word in low for word in ERROR_WORDS)

    def as_dict(self) -> dict:
        return {
            "template": self.template,
            "count": self.count,
            "is_error": self.is_error,
            "sample": self.sample,
            "levels": dict(self.levels),
        }


@dataclass
class Anomaly:
    kind: str
    template: str
    detail: str
    severity: str

    def as_dict(self) -> dict:
        return {"kind": self.kind, "template": self.template,
                "detail": self.detail, "severity": self.severity}


def normalize(line: str) -> str:
    text = TS.sub("<ts>", line)
    text = UUID.sub("<uuid>", text)
    text = IP.sub("<ip>", text)
    text = HEX.sub("<hex>", text)
    text = NUM.sub("<n>", text)
    return re.sub(r"\s+", " ", text).strip()


def cluster_lines(lines: list[str]) -> list[Cluster]:
    groups: dict[str, Cluster] = {}
    for index, raw in enumerate(lines, start=1):
        if not raw.strip():
            continue
        template = normalize(raw)
        cluster = groups.get(template)
        if cluster is None:
            cluster = Cluster(template=template, count=0, sample=raw.strip(), first_line=index)
            groups[template] = cluster
        cluster.count += 1
        match = LEVEL.search(raw)
        if match:
            level = match.group(1).upper().replace("WARNING", "WARN")
            cluster.levels[level] += 1
    return sorted(groups.values(), key=lambda c: c.count, reverse=True)


def detect_anomalies(current: list[Cluster], baseline: list[Cluster] | None = None) -> list[Anomaly]:
    anomalies: list[Anomaly] = []
    base_counts = {c.template: c.count for c in (baseline or [])}
    total = sum(c.count for c in current) or 1

    for cluster in current:
        if cluster.is_error:
            anomalies.append(
                Anomaly(
                    "error-in-log",
                    cluster.template,
                    f"出现 {cluster.count} 次错误日志",
                    "high" if cluster.count > 3 else "medium",
                )
            )
        if baseline is not None:
            before = base_counts.get(cluster.template, 0)
            if before == 0 and cluster.count >= 2:
                anomalies.append(
                    Anomaly(
                        "new-template",
                        cluster.template,
                        f"本次新出现 {cluster.count} 次（基线中不存在）",
                        "medium",
                    )
                )
            elif before and cluster.count >= before * 3 and cluster.count >= 5:
                anomalies.append(
                    Anomaly(
                        "spike",
                        cluster.template,
                        f"较基线放大 {cluster.count / before:.1f} 倍（{before} → {cluster.count}）",
                        "high",
                    )
                )
        if cluster.count / total >= 0.5 and total >= 20:
            anomalies.append(
                Anomaly(
                    "dominant",
                    cluster.template,
                    f"占全部日志 {cluster.count / total:.0%}，可能掩盖其他信息",
                    "low",
                )
            )
    return anomalies


def analyse_file(path: Path, baseline_path: Path | None = None) -> dict:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    current = cluster_lines(lines)
    baseline = None
    if baseline_path and baseline_path.is_file():
        baseline = cluster_lines(
            baseline_path.read_text(encoding="utf-8", errors="replace").splitlines()
        )
    anomalies = detect_anomalies(current, baseline)
    return {
        "file": str(path),
        "lines": len(lines),
        "templates": len(current),
        "clusters": [c.as_dict() for c in current[:30]],
        "anomalies": [a.as_dict() for a in anomalies],
        "error_templates": sum(1 for c in current if c.is_error),
    }


def render(result: dict) -> str:
    lines = [f"日志分析：{result['file']}", ""]
    lines.append(f"总行数 {result['lines']}，模板 {result['templates']} 个，"
                 f"错误模板 {result['error_templates']} 个")
    lines.append("")
    if result["anomalies"]:
        lines.append("异常：")
        for anomaly in result["anomalies"][:15]:
            lines.append(f"  [{anomaly['severity']}] {anomaly['kind']}：{anomaly['detail']}")
            lines.append(f"        {anomaly['template'][:120]}")
        lines.append("")
    else:
        lines.append("未发现异常模板。")
        lines.append("")
    lines.append("Top 模板：")
    for cluster in result["clusters"][:10]:
        mark = "ERR " if cluster["is_error"] else "    "
        lines.append(f"  {mark}{cluster['count']:>5}  {cluster['template'][:110]}")
    return "\n".join(lines)
