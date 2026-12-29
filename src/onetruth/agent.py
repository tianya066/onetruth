"""The testing agent: an LLM chooses the next action, the ledger decides the truth.

Without a model the same loop runs on rules, so `ott do` never depends on AI
being configured. Every step is journaled to `.onetruth/agent/<session>.jsonl`.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import report as report_mod
from .casegen import template
from .demo import DEMO_CASES
from .ingest import docs as docs_mod
from .ingest import openapi as openapi_mod
from .llm import LLM
from .runner import latest_run
from .runner import run as run_cases
from .store import ensure_dir, meta_dir, read_json, write_json
from .trace import check as trace_check
from .trace import load_cases

PROMPT_DIR = Path(__file__).parent / "prompts"
MAX_STEPS = 8


@dataclass
class Step:
    n: int
    thought: str
    action: str
    args: dict
    ok: bool
    result: str
    source: str = "rule"

    def as_dict(self) -> dict:
        return {
            "n": self.n,
            "thought": self.thought,
            "action": self.action,
            "args": self.args,
            "ok": self.ok,
            "result": self.result,
            "source": self.source,
        }


@dataclass
class AgentRun:
    goal: str
    steps: list[Step] = field(default_factory=list)
    finished: bool = False
    summary: str = ""
    next_hint: str = ""
    run_summary: dict | None = None
    journal: Path | None = None


def _prompt(name: str) -> str:
    path = PROMPT_DIR / name
    return path.read_text(encoding="utf-8") if path.is_file() else ""


class Agent:
    def __init__(self, root: Path, llm: LLM | None = None, allow_write: bool = False):
        self.root = Path(root)
        self.meta = meta_dir(self.root)
        self.llm = llm or LLM()
        self.allow_write = allow_write

    # ---------------------------------------------------------------- state
    def state(self) -> dict:
        points = read_json(self.meta / "points" / "points.json", {"points": []})["points"]
        cases = load_cases(self.root)
        last = latest_run(self.root)
        sources = list((self.meta / "sources").glob("*/meta.json")) if (self.meta / "sources").is_dir() else []
        return {
            "sources": len(sources),
            "points": len(points),
            "cases": len(cases),
            "has_run": bool(last),
            "last_counts": (last or {}).get("counts", {}),
            "last_run_id": (last or {}).get("run_id"),
            "write_cases": sum(1 for c in cases if c.get("write")),
        }

    def _state_text(self, st: dict) -> str:
        return (
            f"来源文档 {st['sources']} 份；需求点 {st['points']} 个；"
            f"用例 {st['cases']} 条（写操作 {st['write_cases']} 条）；"
            f"最近运行：{st['last_run_id'] or '无'} {json.dumps(st['last_counts'], ensure_ascii=False)}"
        )

    # ------------------------------------------------------------------ loop
    def do(self, goal: str, max_steps: int = MAX_STEPS, demo: bool = False, base_url: str | None = None) -> AgentRun:
        session = time.strftime("%Y%m%dT%H%M%S")
        journal = ensure_dir(self.meta / "agent") / f"{session}.jsonl"
        run = AgentRun(goal=goal, journal=journal)

        for n in range(1, max_steps + 1):
            st = self.state()
            done = [s.action for s in run.steps if s.ok]
            decision, source = self._decide(goal, st, demo, done)
            action = decision.get("action", "finish")
            args = decision.get("args") or {}
            thought = decision.get("thought", "")

            # Never spin on the same action: an agent that repeats itself has nothing to add.
            if action != "finish" and done.count(action) >= 2:
                run.finished = True
                run.summary = f"动作 {action} 已重复执行，停止以避免空转。"
                run.next_hint = "改用 ott report / ott triage 单独排查。"
                run.steps.append(Step(n, "检测到重复动作，主动收尾", "finish", {}, True, run.summary, "guard"))
                break

            if action == "finish":
                run.finished = True
                run.summary = args.get("summary") or decision.get("summary") or "已结束。"
                run.next_hint = args.get("next") or ""
                step = Step(n, thought, "finish", args, True, run.summary, source)
                run.steps.append(step)
                self._journal(journal, step, st)
                break

            ok, text, extra = self._act(action, args, demo, base_url)
            step = Step(n, thought, action, args, ok, text, source)
            run.steps.append(step)
            self._journal(journal, step, st)
            if extra and extra.get("run_summary"):
                run.run_summary = extra["run_summary"]
            if not ok and fn_fatal(action, text):
                run.summary = text
                run.finished = True
                run.next_hint = "先补齐前置条件，再重跑 ott do。"
                break

        if not run.finished:
            run.summary = f"达到最大步数 {max_steps}，已停止。"
            run.next_hint = "缩小目标范围，或直接使用 ott run / ott report。"
        return run

    # -------------------------------------------------------------- decision
    def _decide(self, goal: str, st: dict, demo: bool, done: list[str]) -> tuple[dict, str]:
        if self.llm.available() and self.llm.usage.calls < self.llm.config.max_calls:
            user = (
                f"目标：{goal}\n"
                f"当前状态：{self._state_text(st)}\n"
                f"是否 demo 模式：{demo}\n"
                f"写授权：{self.allow_write}\n"
                "请输出下一步动作。"
            )
            user += f"\n已完成的动作：{done}"
            out = self.llm.chat_json(_prompt("agent_plan.md"), user)
            if out and out.get("action"):
                return out, "ai"
        return self._rule_decide(st, demo, done), "rule"

    def _rule_decide(self, st: dict, demo: bool, done: list[str]) -> dict:
        """Deterministic fallback: honest, boring, always works."""
        if "report" in done:
            return {
                "thought": "报告已生成，收尾",
                "action": "finish",
                "args": {
                    "summary": "流程完成：已执行并出具报告，结论以台账为准。",
                    "next": "ott report --print 查看全文",
                },
            }
        if "triage" in done:
            return {"thought": "归因已产出，出报告", "action": "report", "args": {}}
        if demo and st["cases"] == 0 and "run" not in done:
            return {
                "thought": "示例模式且无用例，先装载示例用例",
                "action": "run",
                "args": {"demo": True},
            }
        if st["cases"] == 0 and st["points"] > 0 and "casegen" not in done:
            return {
                "thought": "有需求点但没有用例，先生成草稿并入库",
                "action": "casegen",
                "args": {"depth": "standard"},
            }
        if st["cases"] == 0:
            return {
                "thought": "没有需求点也没有用例，需要先摄取文档",
                "action": "finish",
                "args": {
                    "summary": "缺少输入：请先 ott ingest <需求文档或 OpenAPI>。",
                    "next": "ott ingest docs/requirement.md",
                },
            }
        if not st["has_run"] or "run" not in done:
            return {
                "thought": "有用例但没跑过，执行一次",
                "action": "run",
                "args": {"demo": demo},
            }
        if st["last_counts"].get("FAIL"):
            return {
                "thought": "上次运行有失败，先给出根因候选",
                "action": "triage",
                "args": {},
            }
        return {"thought": "流程已走完，出报告并收尾", "action": "report", "args": {}}

    # ---------------------------------------------------------------- action
    def _act(self, action: str, args: dict, demo: bool, base_url: str | None):
        try:
            if action == "ingest":
                return self._ingest(args.get("path"))
            if action == "casegen":
                return self._casegen(args.get("depth", "standard"))
            if action == "run":
                return self._run(args.get("demo", demo), args.get("base_url") or base_url)
            if action == "triage":
                return self._triage()
            if action == "report":
                return self._report()
            if action == "trace":
                problems = trace_check(self.root, latest_run(self.root), load_cases(self.root))
                if problems:
                    return False, f"{len(problems)} 处断链：" + "；".join(problems[:3]), None
                return True, "追溯链完整。", None
            if action == "secure":
                return self._secure(args.get("target"), args.get("scope"), args.get("demo", demo))
            return False, f"未知动作 {action}", None
        except SystemExit as exc:
            return False, f"动作失败：{exc}", None
        except Exception as exc:  # noqa: BLE001 - 单步失败记录原因并继续，不中断整个 agent 流程
            return False, f"动作异常：{type(exc).__name__}: {exc}", None

    def _ingest(self, path: str | None):
        if not path:
            return False, "缺少 path 参数", None
        p = Path(path)
        if not p.is_file():
            return False, f"文件不存在：{p}", None
        if p.suffix.lower() in (".json", ".yaml", ".yml"):
            contract = openapi_mod.read_contract(p)
            write_json(self.meta / "parsed" / contract["source_id"] / "endpoints.json", contract)
            points = openapi_mod.extract_points(contract)
        else:
            doc = docs_mod.read_document(p)
            write_json(self.meta / "parsed" / doc["source_id"] / "source.json", doc)
            points = docs_mod.extract_points(doc)
        existing = read_json(self.meta / "points" / "points.json", {"points": []})
        known = {x["id"] for x in existing["points"]}
        existing["points"].extend([x for x in points if x["id"] not in known])
        write_json(self.meta / "points" / "points.json", existing)
        return True, f"摄取 {p.name}，新增需求点 {len(points)} 个", None

    def _casegen(self, depth: str):
        points = read_json(self.meta / "points" / "points.json", {"points": []})["points"]
        if not points:
            return False, "没有需求点，先摄取文档", None
        endpoints: list[dict] = []
        for parsed in (self.meta / "parsed").glob("*/endpoints.json"):
            endpoints.extend(read_json(parsed, {"endpoints": []}).get("endpoints", []))
        draft = template.generate(points, endpoints, depth)
        write_json(self.meta / "cases" / "draft.json", draft)
        write_json(self.meta / "cases" / "cases.json", {"cases": draft["cases"]})
        return (
            True,
            (f"生成并通过评审入库 {len(draft['cases'])} 条（depth={depth}），"
            f"待确认项 {len(draft['open_questions'])} 个"),
            None,
        )

    def _run(self, demo: bool, base_url: str | None):
        cases = load_cases(self.root)
        if not cases and demo:
            write_json(self.meta / "cases" / "cases.json", DEMO_CASES)
            cases = DEMO_CASES["cases"]
        if not cases:
            return False, "用例库为空", None

        if demo:
            from .demo_server import DemoServer

            with DemoServer() as server:
                summary = run_cases(cases, server.base_url, self.root)
        else:
            if not base_url:
                return False, "缺少 base_url（--base-url 或 ONETRUTH_BASE_URL）", None
            summary = run_cases(cases, base_url, self.root)

        counts = summary["counts"]
        text = "运行完成：" + "，".join(f"{k}={v}" for k, v in counts.items() if v)
        text += f"；通过率 {summary['pass_rate']}"
        return True, text, {"run_summary": summary}

    def _triage(self):
        summary = latest_run(self.root)
        if not summary:
            return False, "没有运行记录可分析", None
        failures = [r for r in summary.get("results", []) if r["verdict"] == "FAIL"]
        if not failures:
            return True, "上次运行没有失败项，无需归因", None

        digest = [
            {
                "case_id": r["case_id"],
                "title": r.get("title"),
                "reason": r.get("reason"),
                "evidence": r.get("evidence"),
                "steps": r.get("steps"),
            }
            for r in failures[:5]
        ]

        if self.llm.available():
            out = self.llm.chat_json(
                _prompt("triage.md"),
                "失败明细（JSON）：\n" + json.dumps(digest, ensure_ascii=False)[:6000],
            )
            if out and out.get("candidates"):
                path = ensure_dir(self.meta / "runs") / f"triage-{summary['run_id']}.json"
                write_json(path, out)
                top = out["candidates"][0]
                return (
                    True,
                    (f"归因 {len(out['candidates'])} 条候选；最高：{top.get('class')} / "
                    f"{top.get('cause')}（confidence {top.get('confidence')}）→ {path.name}"),
                    None,
                )

        # rule-based fallback: classify from the evidence we already have
        rules = []
        for item in digest:
            reason = (item.get("reason") or "").lower()
            if "请求失败" in (item.get("reason") or "") or "connect" in reason:
                cls, hint = "env_issue", "确认服务已启动、地址与端口正确"
            elif "期望状态" in (item.get("reason") or ""):
                cls, hint = "product_defect", "实现与需求不一致，附期望/实际给研发"
            else:
                cls, hint = "unknown", "补一条更细的断言或抓包证据"
            rules.append(
                {
                    "case_id": item["case_id"],
                    "class": cls,
                    "cause": item.get("reason"),
                    "confidence": 0.4,
                    "next_action": hint,
                    "source": "rule",
                }
            )
        path = ensure_dir(self.meta / "runs") / f"triage-{summary['run_id']}.json"
        write_json(path, {"candidates": rules, "missing_evidence": ["未启用模型，归因为规则推断"]})
        return True, f"规则归因 {len(rules)} 条 → {path.name}（启用模型可获得更细根因）", None

    def _report(self):
        summary = latest_run(self.root)
        if not summary:
            return False, "没有运行记录", None
        md = report_mod.write_report(self.root, summary)
        return True, f"报告已生成：{md}", None

    def _secure(self, target: str | None, scope_path: str | None, demo: bool):
        from .security import demo_server as sec_demo
        from .security import scanner
        from .security.scope import ScopeError, load_scope

        try:
            if demo:
                with sec_demo.InsecureDjangoServer() as server:
                    summary = scanner.scan(server.base_url, scanner.demo_scope(server.base_url), self.root)
            else:
                if not target:
                    return False, "安全测试需要 target 与 scope；未提供则不执行", None
                summary = scanner.scan(target, load_scope(scope_path), self.root)
        except ScopeError as exc:
            return False, f"拒绝执行：{exc}", None

        md = scanner.write_report(self.root, summary)
        sev = "，".join(f"{k}={v}" for k, v in summary["severity_counts"].items() if v)
        return True, f"安全扫描完成：{sev}；报告 {md.name}", None

    # --------------------------------------------------------------- journal
    def _journal(self, path: Path, step: Step, st: dict) -> None:
        record = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "step": step.as_dict(),
            "state": st,
            "llm": self.llm.usage.as_dict(),
        }
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def fn_fatal(action: str, text: str) -> bool:
    """A failure that should stop the loop instead of retrying blindly."""
    return action in ("run", "casegen", "ingest") and text.startswith("动作失败")
