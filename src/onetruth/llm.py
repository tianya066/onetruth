"""OpenAI-compatible LLM client.

Design rules:
  * one client, never `requests.post` scattered around the codebase
  * JSON only, validated by the caller
  * always optional: `available()` false means manual mode still works
  * every call is metered (tokens / model / cost) into the agent journal
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field

DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_TIMEOUT = 120


@dataclass
class Usage:
    model: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    calls: int = 0
    failures: int = 0
    notes: list[str] = field(default_factory=list)

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def as_dict(self) -> dict:
        return {
            "model": self.model,
            "calls": self.calls,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "failures": self.failures,
            "notes": self.notes,
        }


@dataclass
class LLMConfig:
    base_url: str = ""
    api_key: str = ""
    model: str = DEFAULT_MODEL
    timeout: int = DEFAULT_TIMEOUT
    max_calls: int = 20

    @classmethod
    def from_env(cls) -> "LLMConfig":
        base = (
            os.environ.get("ONETRUTH_LLM_BASE_URL")
            or os.environ.get("OPENAI_BASE_URL")
            or ""
        ).rstrip("/")
        key = os.environ.get("ONETRUTH_LLM_API_KEY") or os.environ.get("OPENAI_API_KEY") or ""
        model = os.environ.get("ONETRUTH_LLM_MODEL") or DEFAULT_MODEL
        max_calls = int(os.environ.get("ONETRUTH_LLM_MAX_CALLS") or 20)
        return cls(base_url=base, api_key=key, model=model, max_calls=max_calls)


class LLM:
    def __init__(self, config: LLMConfig | None = None):
        self.config = config or LLMConfig.from_env()
        self.usage = Usage(model=self.config.model)

    # ------------------------------------------------------------------ state
    def available(self) -> bool:
        return bool(self.config.base_url)

    def disabled_reason(self) -> str:
        if not self.config.base_url:
            return "未配置 ONETRUTH_LLM_BASE_URL（AI 功能关闭，手工模式可用）"
        if self.usage.calls >= self.config.max_calls:
            return f"本次会话调用已达上限 {self.config.max_calls} 次"
        return ""

    # -------------------------------------------------------------------- call
    def chat_json(self, system: str, user: str, *, temperature: float = 0.2) -> dict | None:
        """Return parsed JSON or None. Never raises for network or schema issues."""
        if self.available() is False or self.usage.calls >= self.config.max_calls:
            return None

        payload = {
            "model": self.config.model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "response_format": {"type": "json_object"},
        }
        url = f"{self.config.base_url}/chat/completions"
        data = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"

        self.usage.calls += 1
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.config.timeout) as resp:
                body = json.loads(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            self.usage.failures += 1
            self.usage.notes.append(f"HTTP {exc.code}")
            return None
        except Exception as exc:  # noqa: BLE001 - any transport failure is "no ai"
            self.usage.failures += 1
            self.usage.notes.append(f"{type(exc).__name__}: {exc}")
            return None

        usage = body.get("usage") or {}
        self.usage.prompt_tokens += int(usage.get("prompt_tokens") or 0)
        self.usage.completion_tokens += int(usage.get("completion_tokens") or 0)

        content = ((body.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        return _parse_json(content)


def _parse_json(text: str) -> dict | None:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```")[1] if "```" in text[3:] else text[3:]
        if text.lstrip().startswith("json"):
            text = text.lstrip()[4:]
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            parsed = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            return None
    return parsed if isinstance(parsed, dict) else None
