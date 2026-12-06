# 安全测试

## 定位

OTT 的安全测试是**非破坏性检查**，用来在功能回归之外补一层基线：
把常见配置类与鉴权类问题尽早暴露，并把结果并入同一套七态台账与证据链。

它不替代专业渗透测试，也不做破坏性验证。

## 三条硬规则

1. **没有授权范围就不扫描。**
   `ott secure` 必须带 `--scope scope.json`，且 `authorized: true`、目标在 `targets` 白名单内、未过期。
   缺任何一项直接拒绝执行（退出码 4），不是警告。
2. **只发非破坏性请求。**
   探针只做「反射」与「报错特征」验证：一个 `<ott-probe>` 字符串、一个单引号。
   **不发** `DROP`、不写文件、不上传、不压测、不跑 RCE payload。
3. **不覆盖的要说清楚。**
   报告固定包含「本次不覆盖」段落：业务逻辑漏洞、破坏性测试、供应链漏洞。

## 授权范围文件

```json
{
  "authorized": true,
  "targets": ["http://127.0.0.1:8080", "*.staging.example.com"],
  "environment": "staging",
  "note": "2026-12 迭代回归，授权人：安全组",
  "expires": "2026-12-31",
  "max_requests": 200,
  "allow_write_probes": false
}
```

| 字段 | 作用 |
|---|---|
| `authorized` | 必须为 true，否则拒绝 |
| `targets` | 主机白名单，支持 `*.example.com` |
| `environment` | `prod` 时拒绝对非本机地址做主动探测 |
| `expires` | 过期即拒绝 |
| `max_requests` | 请求上限，防误伤 |

## 检查项

| ID | 检查 | 严重度 | 破坏性 |
|---|---|---|---|
| `SEC-HEADERS-01` | 安全响应头缺失（CSP/HSTS/nosniff/frame-options/referrer） | 中 | 无 |
| `SEC-VER-01` | 响应暴露服务端指纹 | 低 | 无 |
| `SEC-CORS-01` | 反射任意 Origin / 通配 + 凭据 | 高 | 无 |
| `SEC-AUTH-01` | 疑似未鉴权可访问的路径 | 高 | 无 |
| `SEC-AUTH-00` | 路由为 catch-all，鉴权结论不可靠 | 提示 | 无 |
| `SEC-AUTH-02` | 无效令牌被接受 | 严重 | 无 |
| `SEC-IDOR-01` | 顺序标识可遍历（需人工确认对象级授权） | 中 | 无 |
| `SEC-ERR-01` | 错误响应泄露堆栈/框架 | 中 | 无 |
| `SEC-COOKIE-01` | Cookie 缺 HttpOnly/Secure/SameSite | 中 | 无 |
| `SEC-METHOD-01` | 根路径开放 PUT/DELETE/TRACE | 低 | 无 |
| `SEC-XSS-01` | 反射型 XSS（探针字符串被原样返回） | 中 | 无 |
| `SEC-SQLI-01` | 报错型 SQL 注入特征 | 高 | 无 |
| `SEC-RATE-01` | 未见速率限制 | 低 | 无（上限 12 次） |

## 用法

```bash
# 内置不安全示例：无需 scope，自动授予 127.0.0.1
ott secure --demo

# 真实目标：必须给授权范围
ott secure --target https://app.staging.example.com --scope scope.json

# CI：达到 high 及以上就失败
ott secure --target "$STAGING_URL" --scope scope.json --fail-on high
```

## 结果怎么读

| 状态 | 含义 |
|---|---|
| `FAIL` | 确认存在该问题（有证据） |
| `OBSERVATION` | 行为存在，但是否算缺陷取决于设计口径（例如顺序 ID 是否配合对象级授权） |
| `NOT_RUN` | 前置不满足，或检查被跳过（含 catch-all 导致无法判断） |

**未发现问题 ≠ 安全。** 报告末尾会写明本次不覆盖的范围。

## 和 agent 的关系

agent 可以选择 `secure` 动作，但**同样受 scope 门禁约束**：没给 scope 就只返回「拒绝执行」，不会偷偷扫。
MCP 工具 `ott_secure` 行为一致。

## 误报控制

- `SEC-AUTH-01` 会先请求一个随机路径作基线：若随机路径也返回 200（catch-all 路由），
  改为 `SEC-AUTH-00 / NOT_RUN`，而不是把每个路径都报成未鉴权。
- `SEC-IDOR-01` 永远是 `OBSERVATION`：能否遍历与是否越权是两件事，需人工确认对象级授权。
- 探针命中才报；未命中不产生条目，避免刷数量。
