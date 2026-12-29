"""WeChat DevTools adapter, built on the official `wechatide` Skills CLI.

The official rule is explicit: **do not invent tool names or argument shapes -
read `wechatide-tools/references/tools.yaml`**. So this adapter:

  * discovers the exported skill directory and parses that registry;
  * refuses to call any tool id that is not in it;
  * validates required arguments against the registry before invoking;
  * models the real interaction: tools that need a human return
    `status=pending` + `taskId`, which we surface as BLOCKED (or poll when asked).

Reference: https://developers.weixin.qq.com/miniprogram/dev/devtools/Skills.html
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

CLIENT = "OneTruth"
DOC_URL = "https://developers.weixin.qq.com/miniprogram/dev/devtools/Skills.html"
INSTALL = "下载微信开发者工具 Nightly Electron Build 2.02.2607032+ 安装后，终端执行 wechatide"

# Where an exported skill may live. The first hit wins.
SKILL_CANDIDATES = (
    os.environ.get("ONETRUTH_WECHATIDE_SKILL", ""),
    "miniprogram-dev-skill",
    "wechatide-skill",
    r"D:\微信web开发者工具\resources\app.asar.unpacked\wechatide-skill",
    r"C:\Program Files\Tencent\微信开发者工具\resources\app.asar.unpacked\wechatide-skill",
    r"C:\Program Files (x86)\Tencent\微信开发者工具\resources\app.asar.unpacked\wechatide-skill",
)

PENDING_TIMEOUT = float(os.environ.get("ONETRUTH_MP_POLL_SECONDS", "0") or 0)


@dataclass
class ToolDef:
    id: str
    name: str
    group: str
    required: list[str]
    optional: list[str]


MAGIC = {
    b"\x89PNG\r\n\x1a\n": ".png",
    b"\xff\xd8\xff": ".jpg",
    b"RIFF": ".webp",
    b"GIF8": ".gif",
}


def sniff_image(path: Path) -> str | None:
    """Return the real extension from magic bytes (extensions lie often)."""
    try:
        head = Path(path).read_bytes()[:12]
    except OSError:
        return None
    for magic, suffix in MAGIC.items():
        if head.startswith(magic):
            return suffix
    return None


def normalize_image_extension(path: Path) -> Path:
    """Rename the file if its extension does not match its bytes.

    The DevTools screenshot tool writes JPEG even when asked for `.png`.
    Evidence that claims to be a PNG but is a JPEG is exactly the kind of
    small lie this project exists to prevent.
    """
    path = Path(path)
    real = sniff_image(path)
    if real is None or path.suffix.lower() == real:
        return path
    target = path.with_suffix(real)
    path.replace(target)
    return target


@dataclass
class Skill:
    root: Path
    version: str | None
    tools: dict[str, ToolDef]

    def describe(self) -> str:
        return f"{self.root}（version={self.version or '未知'}，工具 {len(self.tools)} 个）"


@dataclass
class Status:
    cli: str | None
    skill: Skill | None
    logged_in: bool | None
    pending: str | None
    detail: str

    @property
    def available(self) -> bool:
        return bool(self.cli and self.skill and self.logged_in)


def _which(name: str) -> str | None:
    return shutil.which(name)


def _read_version(skill_dir: Path) -> str | None:
    path = skill_dir / "skill.yaml"
    if not path.is_file():
        return None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.strip().startswith("version:"):
            return line.split(":", 1)[1].strip().strip('"').strip("'")
    return None


def discover_skill(start: Path | None = None) -> Skill | None:
    roots: list[Path] = []
    if start:
        roots.append(Path(start).resolve())
    roots.append(Path.cwd().resolve())

    seen: set[Path] = set()
    for root in roots:
        for base in (root, *root.parents):
            for name in SKILL_CANDIDATES:
                if not name:
                    continue
                candidate = Path(name)
                if not candidate.is_absolute():
                    candidate = base / name
                if candidate in seen:
                    continue
                seen.add(candidate)
                tools_file = candidate / "wechatide-tools" / "references" / "tools.yaml"
                if tools_file.is_file():
                    return _parse_skill(candidate, tools_file)
    return None


def _parse_skill(root: Path, tools_file: Path) -> Skill | None:
    try:
        data = json.loads(tools_file.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    tools: dict[str, ToolDef] = {}
    for item in data.get("tools") or []:
        tool_id = item.get("id")
        if not tool_id:
            continue
        schema = item.get("inputSchema") or {}
        required = [k for k, v in schema.items() if (v or {}).get("required")]
        optional = [k for k, v in schema.items() if not (v or {}).get("required")]
        tools[tool_id] = ToolDef(
            id=tool_id,
            name=item.get("name") or tool_id,
            group=item.get("group") or "",
            required=required,
            optional=optional,
        )
    return Skill(root=root, version=_read_version(root), tools=tools)


def call(tool_id: str, args: dict, project: Path | None = None,
         timeout: float = 120.0, skill: Skill | None = None) -> dict:
    """Invoke one wechatide tool, validated against the real registry."""
    skill = skill or discover_skill(project)
    if skill is None:
        return {"error": f"未找到 wechatide skill 目录。{INSTALL}", "kind": "no-skill"}
    if tool_id not in skill.tools:
        return {
            "error": f"工具 {tool_id} 不在 tools.yaml 中。可用工具：" +
                     ", ".join(sorted(skill.tools)[:12]) + " …",
            "kind": "unknown-tool",
        }

    definition = skill.tools[tool_id]
    missing = [key for key in definition.required if key not in args]
    if "project" in definition.required and project is not None and "project" not in args:
        args = {**args, "project": str(Path(project).resolve())}
        missing = [key for key in definition.required if key not in args]
    if missing:
        return {"error": f"{tool_id} 缺少必填参数：{', '.join(missing)}", "kind": "bad-args"}

    unknown = [key for key in args if key not in definition.required + definition.optional]
    if unknown:
        return {
            "error": f"{tool_id} 不接受参数：{', '.join(unknown)}；"
                     f"允许：{', '.join(definition.required + definition.optional)}",
            "kind": "bad-args",
        }

    cli = _which("wechatide")
    if cli is None:
        return {"error": f"wechatide 命令不可用。{INSTALL}", "kind": "no-cli"}

    cmd = [cli, "-c", CLIENT, "-t", tool_id]
    tmp_files: list[Path] = []
    for key, value in args.items():
        if isinstance(value, bool):
            if value:
                cmd.append(f"--{key}")
            continue
        if isinstance(value, (dict, list)):
            tmp = Path.cwd() / f".onetruth-{key}.json"
            tmp.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
            tmp_files.append(tmp)
            cmd += [f"--{key}-file", str(tmp)]
            continue
        if value is None:
            continue
        cmd += [f"--{key}", str(value)]

    try:
        completed = subprocess.run(
            cmd,
            check=False, capture_output=True, text=True, timeout=timeout,
            encoding="utf-8", errors="replace",
        )
    except subprocess.TimeoutExpired:
        return {"error": f"超时（{timeout}s）：{tool_id}", "kind": "timeout"}
    except OSError as exc:
        return {"error": f"{type(exc).__name__}: {exc}", "kind": "oserror"}
    finally:
        for tmp in tmp_files:
            tmp.unlink(missing_ok=True)

    raw = (completed.stdout or "").strip()
    if not raw:
        return {
            "error": f"无输出（退出码 {completed.returncode}）：{(completed.stderr or '')[:300]}",
            "kind": "empty",
        }
    # The CLI prints a banner line before the JSON body.
    start = raw.find("{")
    if start < 0:
        return {"error": f"输出不是 JSON：{raw[:300]}", "kind": "parse"}
    try:
        envelope = json.loads(raw[start:])
    except json.JSONDecodeError:
        return {"error": f"JSON 解析失败：{raw[:300]}", "kind": "parse"}

    # Two envelope shapes exist: success -> {"ok":true,"result":{...}}
    # error -> {"ok":false,"errorType":...,"message":...}
    if envelope.get("ok") is False:
        return {
            "error": envelope.get("message") or "工具返回失败",
            "kind": "tool-error",
            "data": envelope,
        }
    return {"data": envelope, "kind": "ok"}


def poll(task_id: str, timeout: float, skill: Skill | None = None) -> dict:
    """Poll an async task until it leaves pending, or the budget runs out."""
    deadline = time.time() + timeout
    last: dict = {}
    while time.time() < deadline:
        outcome = call("polling_task_result", {"taskId": task_id}, skill=skill, timeout=30)
        last = outcome
        result = ((outcome.get("data") or {}).get("result") or {})
        if result.get("status") and result["status"] != "pending":
            return outcome
        time.sleep(1.5)
    return last or {"error": f"任务 {task_id} 在 {timeout}s 内未完成", "kind": "timeout"}


def _task_state(envelope: dict) -> tuple[str, str, str]:
    """Return (state, task_id, message) from a wechatide envelope."""
    result = (envelope or {}).get("result") or {}
    status = str(result.get("status") or "")
    task_id = str(result.get("taskId") or "")
    message = str(result.get("message") or "")
    if status == "pending":
        return "pending", task_id, message or "等待用户在开发者工具中操作"
    if result.get("success") is False:
        return "failed", task_id, message or "工具返回失败"
    return "ok", task_id, message


def status(project: Path | None = None) -> Status:
    cli = _which("wechatide")
    skill = discover_skill(project)

    if cli is None:
        return Status(None, skill, None, None, f"未找到 wechatide 命令。{INSTALL}")
    if skill is None:
        return Status(
            cli, None, None, None,
            "找到 wechatide，但未找到 skill 目录（含 wechatide-tools/references/tools.yaml）；"
            "先执行 wechatide 导出 Skill",
        )
    if not skill.version:
        return Status(cli, skill, None, None, "skill.yaml 中缺少 version 字段")

    outcome = call(
        "check_wechatide_status",
        {"skill-version": skill.version},
        project=project,
        skill=skill,
        timeout=45,
    )
    if outcome.get("error"):
        return Status(cli, skill, None, None, outcome["error"])

    state, task_id, message = _task_state(outcome["data"])
    if state == "pending":
        if PENDING_TIMEOUT > 0:
            polled = poll(task_id, PENDING_TIMEOUT, skill=skill)
            data = polled.get("data") or {}
            state, task_id, message = _task_state(data)
            if state == "ok":
                outcome = polled
        if state == "pending":
            return Status(
                cli, skill, None, task_id,
                f"等待授权：请在微信开发者工具弹窗中允许 {CLIENT}（taskId={task_id}）",
            )

    # Real envelope: {"ok":true,"result":{"success":true,"loginExpired":false,
    #                  "loginUser":{...},"versionRelation":"equal", ...}}
    result = outcome["data"].get("result") or {}
    login_expired = result.get("loginExpired")
    user = result.get("loginUser")
    relation = result.get("versionRelation")
    if login_expired is True:
        return Status(cli, skill, False, None, "登录已过期，需要重新扫码（login）")
    if user:
        label = ""
        if isinstance(user, dict):
            label = user.get("nickName") or user.get("openid") or "已登录用户"
        else:
            label = str(user)
        detail = f"已登录：{label}"
        if relation and relation != "match":
            detail += f"；skill 版本关系={relation}，建议按提示更新"
        return Status(cli, skill, True, None, detail)
    return Status(cli, skill, None, None, f"状态未知：{message or '未返回登录信息'}")


class MiniprogramAdapter:
    target = "mp-wechat"

    def __init__(self, project: Path | None = None):
        self.project = Path(project).resolve() if project else None

    def status_snapshot(self) -> Status:
        return status(self.project)

    def available(self) -> tuple[bool, str]:
        st = self.status_snapshot()
        return st.available, st.detail

    def run_cases(self, cases: list[dict]) -> list[dict]:
        st = self.status_snapshot()
        if not st.available:
            return [self._blocked(case, st.detail, st.pending) for case in cases]
        return [self._run_one(case, st.skill) for case in cases]

    def _run_one(self, case: dict, skill: Skill | None) -> dict:
        steps = case.get("steps") or []
        if not steps:
            return self._blocked(case, "用例没有 steps（小程序用例必须显式声明 tool 与 args）")

        evidence: list[dict] = []
        for index, step in enumerate(steps, start=1):
            tool = step.get("tool")
            if not tool:
                return self._blocked(
                    case, f"第 {index} 步未声明 tool；小程序适配器不做参数猜测"
                )
            outcome = call(tool, step.get("args") or {}, self.project, skill=skill)
            if outcome.get("error"):
                return self._result(case, "FAIL", f"第 {index} 步失败：{outcome['error']}", evidence)

            state, task_id, message = _task_state(outcome["data"])
            evidence.append({"step": index, "tool": tool, "state": state, "taskId": task_id})
            if state == "pending":
                return self._result(
                    case, "BLOCKED",
                    f"第 {index} 步需要人工处理：{message}（taskId={task_id}）",
                    evidence,
                )
            if state == "failed":
                return self._result(case, "FAIL", f"第 {index} 步：{message}", evidence)

            # If the step produced a file, record its *real* format.
            produced = ((outcome["data"].get("result") or {}).get("path")
                        or ((outcome["data"].get("result") or {}).get("data") or {}).get("path"))
            if produced and Path(produced).is_file():
                final = normalize_image_extension(Path(produced))
                evidence[-1]["path"] = str(final)
                evidence[-1]["format"] = sniff_image(final)

            expect = step.get("expect") or {}
            data = (outcome["data"].get("result") or {}).get("data") or {}
            for key, want in expect.items():
                got = data.get(key) if isinstance(data, dict) else None
                if got != want:
                    return self._result(
                        case, "FAIL",
                        f"第 {index} 步断言不符：{key} 期望 {want!r}，实际 {got!r}",
                        evidence,
                    )
        return self._result(case, "PASS", "工具调用与断言全部通过", evidence)

    @staticmethod
    def _result(case: dict, verdict: str, reason: str, evidence: list) -> dict:
        return {
            "case_id": case.get("id", "?"),
            "title": case.get("title", ""),
            "target": "mp-wechat",
            "source_point": case.get("source_point"),
            "verdict": verdict,
            "reason": reason,
            "evidence": evidence,
        }

    def _blocked(self, case: dict, reason: str, task_id: str | None = None) -> dict:
        return self._result(
            case, "BLOCKED", reason,
            [{"checklist": [
                "安装微信开发者工具 Nightly Electron Build 2.02.2607032+",
                "终端执行 wechatide，导出 Skill 并让 OTT 发现（或设 ONETRUTH_WECHATIDE_SKILL）",
                "在开发者工具中登录，并在授权弹窗中允许 OneTruth",
                "项目根目录包含有效 project.config.json（appid 不能为空或 touristappid）",
            ], "taskId": task_id}],
        )
