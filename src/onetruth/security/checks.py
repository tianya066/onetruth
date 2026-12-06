"""Non-destructive security checks.

Every check here is read-only or a bounded number of harmless requests. Nothing
writes data, uploads files, or runs destructive payloads. Findings carry a
severity, the evidence that produced them, and a concrete remediation.
"""

from __future__ import annotations

import json
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from urllib.parse import urlparse

SEVERITIES = ("critical", "high", "medium", "low", "info")

# Payloads are inert reflectors only: they prove a value is echoed or interpreted,
# never drop tables, write files, or spawn shells.
XSS_PROBE = "<ott-probe>"
SQLI_PROBE = "'"
SQLI_MARKERS = (
    "you have an error in your sql syntax",
    "sqlstate",
    "ora-0",
    "pg_query",
    "sqlite error",
    "unclosed quotation mark",
)
STACK_MARKERS = (
    "traceback (most recent call last)",
    "at java.",
    "at sun.reflect",
    "stack trace",
    "werkzeug debugger",
    "django debug",
    "notice: undefined",
    "fatal error:",
    "node_modules",
)

SECURITY_HEADERS = {
    "strict-transport-security": ("medium", "启用 HSTS，强制 HTTPS"),
    "content-security-policy": ("medium", "配置 CSP，限制脚本与内联执行"),
    "x-content-type-options": ("low", "设置 X-Content-Type-Options: nosniff"),
    "x-frame-options": ("low", "设置 X-Frame-Options 或 CSP frame-ancestors"),
    "referrer-policy": ("low", "设置 Referrer-Policy，避免泄露来源地址"),
}


@dataclass
class Finding:
    id: str
    title: str
    severity: str
    state: str  # FAIL / OBSERVATION / NOT_RUN
    detail: str
    evidence: dict = field(default_factory=dict)
    remediation: str = ""
    refs: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "severity": self.severity,
            "state": self.state,
            "detail": self.detail,
            "evidence": self.evidence,
            "remediation": self.remediation,
            "refs": self.refs,
        }


def _request(url: str, method: str = "GET", timeout: float = 8.0,
             headers: dict | None = None, body: bytes | None = None) -> dict:
    req = urllib.request.Request(url, method=method, data=body, headers=headers or {})
    started = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(64_000).decode("utf-8", errors="replace")
            return {
                "status": resp.status,
                "headers": {k.lower(): v for k, v in resp.getheaders()},
                "raw_headers": resp.getheaders(),
                "body": raw,
                "elapsed_ms": int((time.time() - started) * 1000),
            }
    except urllib.error.HTTPError as exc:
        raw = exc.read(64_000).decode("utf-8", errors="replace")
        return {
            "status": exc.code,
            "headers": {k.lower(): v for k, v in exc.headers.items()},
            "raw_headers": list(exc.headers.items()),
            "body": raw,
            "elapsed_ms": int((time.time() - started) * 1000),
        }
    except (urllib.error.URLError, OSError, ssl.SSLError) as exc:
        return {"error": f"{type(exc).__name__}: {exc}", "elapsed_ms": int((time.time() - started) * 1000)}


# --------------------------------------------------------------------- checks
def check_headers(base: str) -> list[Finding]:
    resp = _request(base)
    if "error" in resp:
        return [Finding("SEC-HEADERS-01", "安全响应头检查", "info", "NOT_RUN",
                        f"目标不可达：{resp['error']}")]
    headers = resp["headers"]
    findings = []
    missing = [h for h in SECURITY_HEADERS if h not in headers]
    if missing:
        findings.append(Finding(
            "SEC-HEADERS-01",
            f"缺少 {len(missing)} 项安全响应头",
            "medium",
            "FAIL",
            "缺失：" + ", ".join(missing),
            evidence={"status": resp["status"], "headers": headers, "missing": missing},
            remediation="在网关或应用层补齐缺失的响应头",
            refs=["CWE-693", "OWASP A05:2021"],
        ))
    server = headers.get("server", "")
    powered = headers.get("x-powered-by", "")
    if server or powered:
        findings.append(Finding(
            "SEC-VER-01",
            "响应暴露服务端指纹",
            "low",
            "OBSERVATION",
            f"Server={server!r} X-Powered-By={powered!r}",
            evidence={"server": server, "x_powered_by": powered},
            remediation="移除或泛化 Server / X-Powered-By 头",
            refs=["CWE-200"],
        ))
    return findings


def check_cors(base: str) -> list[Finding]:
    probe = "https://ott-probe.example"
    resp = _request(base, headers={"Origin": probe})
    if "error" in resp:
        return [Finding("SEC-CORS-01", "CORS 配置检查", "info", "NOT_RUN",
                        f"目标不可达：{resp['error']}")]
    acao = resp["headers"].get("access-control-allow-origin", "")
    acac = resp["headers"].get("access-control-allow-credentials", "")
    if acao == "*" and acac.lower() == "true":
        return [Finding(
            "SEC-CORS-01",
            "CORS 同时允许任意来源与携带凭据",
            "high",
            "FAIL",
            "Access-Control-Allow-Origin=* 且 Allow-Credentials=true",
            evidence={"acao": acao, "acac": acac},
            remediation="改为白名单回显来源，并避免与凭据同时开启通配",
            refs=["CWE-942", "OWASP A05:2021"],
        )]
    if acao == probe:
        return [Finding(
            "SEC-CORS-01",
            "CORS 反射任意来源",
            "high",
            "FAIL",
            f"Origin {probe} 被原样回显",
            evidence={"acao": acao},
            remediation="使用固定白名单，不直接回显 Origin",
            refs=["CWE-942"],
        )]
    if acao:
        return [Finding("SEC-CORS-01", "CORS 已开启", "info", "OBSERVATION",
                        f"Access-Control-Allow-Origin={acao}", evidence={"acao": acao})]
    return []


def check_auth(base: str, paths: list[str] | None = None) -> list[Finding]:
    # Baseline first: a catch-all route answers 200 to everything, which would
    # otherwise make every "protected" path look exposed. Compare, don't guess.
    baseline = _request(base.rstrip("/") + "/ott-nonexistent-" + uuid.uuid4().hex[:8])
    catch_all = baseline.get("status") == 200

    findings = []
    for path in paths or ["/admin", "/api/admin", "/internal"]:
        url = base.rstrip("/") + path
        resp = _request(url)
        if "error" in resp:
            continue
        if catch_all:
            findings.append(Finding(
                "SEC-AUTH-00",
                "路由为 catch-all，未鉴权判断不可靠",
                "info",
                "NOT_RUN",
                f"随机路径也返回 200（{baseline.get('status')}），"
                f"无法区分真实页面与兜底页；{path} 仍需人工确认",
                evidence={"baseline_status": baseline.get("status")},
                remediation="在 scope 中显式列出需鉴权的端点，或提供 404 语义",
            ))
            break
        if resp["status"] == 200 and "error" not in resp["body"].lower()[:200]:
            findings.append(Finding(
                f"SEC-AUTH-01:{path}",
                f"疑似未鉴权可访问：{path}",
                "high",
                "FAIL",
                f"未携带任何凭据时 {path} 返回 200",
                evidence={"url": url, "status": resp["status"], "snippet": resp["body"][:200]},
                remediation="该路径应要求认证与授权；若为公开资源，请在 scope 中标注为预期",
                refs=["CWE-306", "OWASP A01:2021"],
            ))
    return findings


def check_invalid_token(base: str, path: str = "/api/profile") -> list[Finding]:
    url = base.rstrip("/") + path
    resp = _request(url, headers={"Authorization": "Bearer ott-invalid-token"})
    if "error" in resp:
        return [Finding("SEC-AUTH-02", "无效令牌校验", "info", "NOT_RUN",
                        f"目标不可达：{resp['error']}")]
    if resp["status"] == 200:
        return [Finding(
            "SEC-AUTH-02",
            "无效令牌被接受",
            "critical",
            "FAIL",
            f"携带伪造令牌访问 {path} 返回 200",
            evidence={"url": url, "status": resp["status"], "snippet": resp["body"][:200]},
            remediation="所有受保护端点必须校验令牌签名与有效期",
            refs=["CWE-287", "OWASP A07:2021"],
        )]
    return []


def check_idor(base: str, template: str = "/tasks/{id}", ids=(1, 2, 3)) -> list[Finding]:
    hits = []
    for ident in ids:
        url = base.rstrip("/") + template.replace("{id}", str(ident))
        resp = _request(url)
        if "error" in resp or resp["status"] != 200:
            continue
        hits.append({"id": ident, "status": 200, "snippet": resp["body"][:120]})
    if len(hits) >= 2:
        return [Finding(
            "SEC-IDOR-01",
            "顺序标识可直接遍历",
            "medium",
            "OBSERVATION",
            f"{len(hits)} 个相邻标识均返回 200；需确认是否存在对象级授权",
            evidence={"hits": hits},
            remediation="对每个对象校验归属（对象级授权），不要只校验登录态",
            refs=["CWE-639", "OWASP A01:2021"],
        )]
    return []


def check_error_leak(base: str, path: str = "/tasks/not-a-number") -> list[Finding]:
    url = base.rstrip("/") + path
    resp = _request(url)
    if "error" in resp:
        return []
    body = resp["body"].lower()
    markers = [m for m in STACK_MARKERS if m in body]
    if markers:
        return [Finding(
            "SEC-ERR-01",
            "错误响应泄露堆栈或框架信息",
            "medium",
            "FAIL",
            f"命中特征：{', '.join(markers)}",
            evidence={"url": url, "status": resp["status"], "snippet": resp["body"][:400]},
            remediation="生产环境关闭详细错误，返回统一错误码",
            refs=["CWE-209", "OWASP A05:2021"],
        )]
    return []


def check_cookies(base: str) -> list[Finding]:
    resp = _request(base)
    if "error" in resp:
        return []
    findings = []
    for name, value in resp.get("raw_headers", []):
        if name.lower() != "set-cookie":
            continue
        low = value.lower()
        missing = [flag for flag in ("httponly", "secure", "samesite") if flag not in low]
        if missing:
            findings.append(Finding(
                "SEC-COOKIE-01",
                "Cookie 缺少安全属性",
                "medium",
                "FAIL",
                f"缺少：{', '.join(missing)}",
                evidence={"cookie": value.split(";")[0], "missing": missing},
                remediation="设置 HttpOnly、Secure、SameSite=Lax/Strict",
                refs=["CWE-1004", "OWASP A05:2021"],
            ))
    return findings


def check_methods(base: str) -> list[Finding]:
    allowed = []
    for method in ("PUT", "DELETE", "TRACE", "OPTIONS"):
        resp = _request(base, method=method)
        if "error" in resp:
            continue
        if resp["status"] < 400 or resp["headers"].get("allow"):
            allowed.append({"method": method, "status": resp["status"],
                            "allow": resp["headers"].get("allow", "")})
    risky = [a for a in allowed if a["method"] in ("PUT", "DELETE", "TRACE")]
    if risky:
        return [Finding(
            "SEC-METHOD-01",
            "根路径开放高风险方法",
            "low",
            "OBSERVATION",
            "方法：" + ", ".join(f"{a['method']}({a['status']})" for a in risky),
            evidence={"allowed": allowed},
            remediation="仅开放必要方法；TRACE 应禁用",
            refs=["CWE-650"],
        )]
    return []


def check_injection(base: str, path: str = "/tasks?q=") -> list[Finding]:
    """Reflection / error-based probes only. No destructive payloads."""
    findings = []
    for probe, markers, label, sev in (
        (SQLI_PROBE, SQLI_MARKERS, "SQL 注入（报错型）", "high"),
        (XSS_PROBE, (), "反射型 XSS", "medium"),
    ):
        url = base.rstrip("/") + path + urllib.parse.quote(probe, safe="")
        resp = _request(url)
        if "error" in resp:
            continue
        body = resp["body"]
        low = body.lower()
        if markers and any(m in low for m in markers):
            findings.append(Finding(
                "SEC-SQLI-01" if markers else "SEC-XSS-01",
                label,
                sev,
                "FAIL",
                "单引号触发数据库报错特征",
                evidence={"url": url, "snippet": body[:400]},
                remediation="使用参数化查询；统一错误响应",
                refs=["CWE-89", "OWASP A03:2021"],
            ))
        elif probe in body:
            findings.append(Finding(
                "SEC-XSS-01",
                label,
                sev,
                "FAIL",
                "探针字符串被原样反射到响应",
                evidence={"url": url, "snippet": body[:400]},
                remediation="输出编码；按上下文转义；加 CSP",
                refs=["CWE-79", "OWASP A03:2021"],
            ))
    return findings


def check_rate_limit(base: str, path: str = "/health", attempts: int = 12) -> list[Finding]:
    codes = []
    for _ in range(attempts):
        resp = _request(base.rstrip("/") + path)
        codes.append(resp.get("status") or 0)
    limited = [c for c in codes if c == 429]
    if not limited:
        return [Finding(
            "SEC-RATE-01",
            "未见速率限制",
            "low",
            "OBSERVATION",
            f"连续 {attempts} 次请求均未被限流（状态 {set(codes)}）",
            evidence={"codes": codes},
            remediation="对认证与写接口加限流；返回 429 与 Retry-After",
            refs=["CWE-770", "OWASP A04:2021"],
        )]
    return []


ALL_CHECKS = (
    check_headers,
    check_cors,
    check_auth,
    check_invalid_token,
    check_idor,
    check_error_leak,
    check_cookies,
    check_methods,
    check_injection,
    check_rate_limit,
)


def run_checks(base: str) -> list[Finding]:
    findings: list[Finding] = []
    for check in ALL_CHECKS:
        try:
            findings.extend(check(base))
        except Exception as exc:  # noqa: BLE001 - a broken check must not hide others
            findings.append(
                Finding(
                    f"SEC-CHECK:{check.__name__}",
                    f"检查执行失败：{check.__name__}",
                    "info",
                    "NOT_RUN",
                    f"{type(exc).__name__}: {exc}",
                )
            )
    return findings
