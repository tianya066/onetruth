# ONE TRUTH · OTT

**不接受没有证据的通过。** · *No pass without proof.*

一个开源、自托管、项目无关的**可审计测试平台 + 测试 agent**：
把「需求/接口文档 → 用例 → 执行 → 七态判定 → 证据 → 报告 → 上线建议」做成一条有门禁、可追溯的流水线。

[![ci](https://github.com/tianya066/onetruth/actions/workflows/ci.yml/badge.svg)](https://github.com/tianya066/onetruth/actions/workflows/ci.yml)
[![python](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/)
[![license](https://img.shields.io/badge/license-MIT-green)](LICENSE)

---

## 三条命令

```bash
pip install -e .
ott init demo
ott do "跑一次冒烟并给我结论" --demo
```

内置示例服务故意带 **3 个已知缺陷**，所以你会看到一份「有红有黄」的真实报告，而不是一片假绿：

```
[1] OK  规则 · run       运行完成：PASS=3，FAIL=1，BLOCKED=1，NOT_RUN=1，OBSERVATION=1；通过率 60.0%
[2] OK  规则 · triage    规则归因 1 条 → triage-xxx.json
[3] OK  规则 · report    报告已生成
[4] OK  规则 · finish    流程完成：已执行并出具报告，结论以台账为准。
```

**没有模型也能跑完。** 配了模型，agent 会自己决定下一步、给出更细的根因。

---

## 为什么要有它

大多数测试工具止步于「跑完了，绿了」。真正让人加班的是这四件事：

| 你遇到的 | OTT 的做法 |
|---|---|
| 跳过被算成通过 | 七态判定，`BLOCKED / NOT_RUN` 不进通过率分母 |
| HTTP 200 就算成功 | 断言必须含业务码、状态推进、回读 |
| 报告数字对不上 | 报告从台账渲染，每个数字可逐条回算 |
| 缺陷找不到出处 | 每条用例带 `anchor`，可回到原文第几节第几行 |
| AI 说「已通过」但没证据 | **agent 不能写判定**，判定由断言与证据产生 |
| 文档改版后不知道跑什么 | 受影响用例标 `stale`，只跑最小回归集（v0.3） |

---

## 七态判定

| 状态 | 含义 | 计入通过率分母 |
|---|---|---|
| `PASS` | 有真实断言且本次通过 | ✅ |
| `FAIL` | 断言失败 | ✅ |
| `OBSERVATION` | 可复现，但业务口径未裁决 | ✅（单列） |
| `BLOCKED` | 前置数据/权限/环境/授权不满足 | ❌ |
| `NOT_RUN` | 显式跳过，**不等于缺陷已修** | ❌ |
| `NON_DEFECT` | 经裁决确认是预期行为 | ❌ |
| `KNOWN_GAP` | 已登记的已知缺口 | ❌ |

全域跳过时通过率显示 **`N/A`**，不是 0%，也不是 100%。

---

## 命令

| 命令 | 作用 |
|---|---|
| `ott doctor` | 环境体检：可用 / 降级可用 / 阻断，并说明影响哪些端 |
| `ott init demo` | 初始化带已知缺陷的示例项目 |
| `ott ingest <path>` | 摄取需求（md/txt/docx）或 OpenAPI（json/yaml） |
| `ott casegen [--depth] [--accept]` | 生成用例草稿；`--accept` 评审后入库 |
| `ott run [--demo] [--base-url]` | 执行并落证据 |
| `ott report [--print]` | 从台账渲染报告 |
| `ott trace` | 断链检查（三类孤儿报错退出） |
| `ott do "<目标>"` | **测试 agent**：自己决定 ingest / casegen / run / triage / report |
| `ott secure` | **安全测试**（非破坏性，必须声明授权范围） |
| `ott status [--json]` | 一屏看项目状态：来源、用例、最近运行、安全扫描、追溯链 |
| `ott eval` | 自检：文档 / 提示词 / 用例不变式 / skill 结构 |
| `ott caps [--json]` | 目标端能力矩阵（不可用项必须说明原因） |
| `ott locator --demo` | 定位降级链验证（离线，不需要浏览器） |
| `ott web --demo` | Web 端执行（需要 Playwright + 浏览器） |
| `ott h5 --demo` | H5 端执行（移动视口 + 触屏，`--device iphone/android/tablet`） |
| `ott db --demo` | 数据库只读断言（三层只读保证） |
| `ott a11y --demo` | 可访问性静态检查（6 条规则） |
| `ott mp` | 微信小程序前置探测（9420 端口 + automator） |
| `ott predict` | 缺陷风险预测（基于历史，可解释） |
| `ott logs <file>` | 日志智能分析（模板聚类 + 异常检测） |
| `ott data` | 测试数据构造（确定性、合成数据） |
| `ott review <file> [--ai]` | 需求 / 计划 / 代码 diff 结构化评审 |
| `ott regress --changed <paths>` | 智能回归范围推荐 |
| `ott skillopt <prompt>` | SkillOpt：验证门控的提示词优化 |

每个命令在 `--help` 里都能看到，且都有等价的手工路径——**向导是入口，不是魔法**。

## 安全测试

功能回归之外补一层基线检查，同样进七态台账与证据链。

```bash
ott secure --demo                                  # 内置不安全示例，看效果
ott secure --target https://app.staging.example.com --scope scope.json
ott secure --target "$URL" --scope scope.json --fail-on high   # CI 用
```

**没有 `--scope` 就拒绝执行**：`authorized: true`、目标在白名单、未过期，缺一项直接退出。
探针只做反射与报错特征验证，不发 `DROP`、不写文件、不上传、不压测。

覆盖 13 项：安全响应头、指纹泄露、CORS 反射、未鉴权访问、无效令牌、IDOR、错误堆栈泄露、
Cookie 属性、危险方法、反射型 XSS、报错型 SQLi、限流缺失。
详见 [docs/SECURITY_TESTING.md](docs/SECURITY_TESTING.md)。

## 多端：先证明规则，再证明页面

定位走一条可降级的链，**每一级降级都留痕**：

```
testid → role+name → text → css → visual → coordinate
```

两条硬规则：

- 降级必须写进证据（命中哪级、跳过哪些），不许静默自愈。
- **写操作封顶在 `visual`**：只剩坐标可用时直接 `BLOCKED`——点错按钮不可逆。

```bash
ott locator --demo     # 离线验证整条链，7/7 通过，无需浏览器
ott caps               # 哪个端能用、为什么不能用
```

详细规则与新增端步骤见 [docs/MULTI_TARGET.md](docs/MULTI_TARGET.md)。

## 数据与体验：两条容易被忽略的线

```bash
ott db --demo      # 只读断言：语法白名单 + 关键字扫描 + SQLite mode=ro
ott a11y --demo    # 可访问性：6 条规则，缺标签的控件同样无法用 role+name 定位
```

**数据库只能读**：`DELETE FROM users` 这类语句会在执行前被拒绝（`BLOCKED`），而不是"试试看"。
详见 [docs/DB_ASSERTIONS.md](docs/DB_ASSERTIONS.md) 与 [docs/ACCESSIBILITY.md](docs/ACCESSIBILITY.md)。

**可访问性不是附加题**：`A11Y-LABEL-01` 命中的控件，往往正是定位链里只能靠坐标点的那个。
修可访问性和让测试更稳定，是同一个投入。

## AI 能力（模型可选，护栏必在）

```bash
ott predict                                      # 缺陷预测：每条分数都带依据
ott logs app.log --baseline last-week.log        # 日志：模板聚类 + 新模板/放大
ott data --count 10 --out fixtures.json           # 合成数据：seed 可复现
ott review requirement.md                        # 规则评审（不需要模型）
ott review requirement.md --ai                   # 模型补充，标「待确认」
ott regress --changed src/order/cancel.py        # 只跑该跑的
ott skillopt triage --apply                      # 验证分不提升就拒绝改提示词
```

三条不可越过的线：

1. **AI 不判 PASS/FAIL**——判定只来自断言与证据。
2. **AI 发现必须带原文引用**，否则丢弃；且永远标 `needs_review`。
3. **提示词改动必须过评测集**——`ott skillopt` 只在分数严格提升时采纳（借鉴 microsoft/SkillOpt）。

详见 [docs/AI_CAPABILITIES.md](docs/AI_CAPABILITIES.md)。

---

## 接入 AI 客户端

### MCP（任何客户端通用）

```bash
ott-mcp        # stdio server
```

暴露 8 个工具：`ott_doctor` `ott_ingest` `ott_casegen` `ott_run` `ott_triage` `ott_report` `ott_trace` `ott_do`。
另有 3 个资源（`ott://status`、`ott://report/latest`、`ott://security/latest`）与 3 个提示模板（冒烟 / 草稿评审 / 失败归因）。

Claude Desktop / Claude Code / Codex / Cursor 等配置示例：

```json
{
  "mcpServers": {
    "onetruth": { "command": "ott-mcp", "args": [] }
  }
}
```

### Skills（带护栏的提示词）

`skills/` 下有 4 个可直接加载的 skill：

| skill | 触发 |
|---|---|
| `ott-onboard` | 「这个项目能不能测」→ 识别端、体检、建议首批用例 |
| `ott-casegen` | 「根据需求生成用例」→ 草稿 + 待确认项 |
| `ott-triage` | 「这条为什么失败」→ 根因候选 + 下一步 |
| `ott-release-advice` | 「能不能发」→ 三选一结论 + 前置条件 |

每个 skill 都写死了护栏：不许编规则、不许绕过门禁、不许把草稿说成已覆盖。

---

## AI 配置（可选）

```bash
# 本地模型
ollama pull qwen2.5:7b
export ONETRUTH_LLM_BASE_URL=http://127.0.0.1:11434/v1

# 或任意 OpenAI 兼容端点
export ONETRUTH_LLM_BASE_URL=https://api.openai.com/v1
export ONETRUTH_LLM_API_KEY=sk-...
export ONETRUTH_LLM_MODEL=gpt-4o-mini
```

不配置时：`ott doctor` 会显示「AI 未启用：手工模式」，其余功能全部可用。

---

## 项目结构

```
src/onetruth/
  cli.py          CLI 入口
  agent.py        agent 回路（AI 选动作，台账定真值）+ journal
  llm.py          OpenAI 兼容客户端（无依赖，可关闭）
  ingest/         文档与 OpenAPI 摄取（带 anchor）
  casegen/        规则式用例生成（无需模型）
  runner.py       HTTP 执行 + 七态归类 + 证据落盘
  report.py       从台账渲染报告
  trace.py        断链检查
  demo_server.py  带 3 个已知缺陷的示例服务
  mcp_server.py   MCP stdio server
prompts/          提示词资产（版本化）
skills/           4 个可复用 skill
docs/             PRD / ADR / 数据模型 / 版本策略
```

---

## 路线图

见 [ROADMAP.md](ROADMAP.md)。下一步：Web/H5、小程序、Android 适配器，以及「只跑该跑的那部分」的影响分析。

## 安装与部署

```bash
pip install git+https://github.com/tianya066/onetruth.git   # 最快
docker build -t onetruth/ott .                             # 不装 Python
docker run --rm -v "$PWD:/work" onetruth/ott doctor
```

缺什么工具，`ott doctor` 会给出**当前平台**的安装命令（winget / brew / apt）。
完整说明见 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)。

## 贡献

见 [CONTRIBUTING.md](CONTRIBUTING.md)。示例数据请使用中性领域（任务/文章/短链接），不要提交任何真实业务数据。

## License

MIT
