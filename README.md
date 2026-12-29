<p align="center">
  <img src="docs/assets/logo.svg" width="96" height="96" alt="ONE TRUTH">
</p>

<h1 align="center">ONE TRUTH · OTT</h1>

<p align="center">
  <strong>不接受没有证据的通过。</strong><br>
  <em>No pass without proof.</em>
</p>

<p align="center">
  <strong>简体中文</strong> · <a href="README.en.md">English</a>
</p>

<p align="center">
  <a href="https://github.com/tianya066/onetruth/actions/workflows/ci.yml"><img src="https://github.com/tianya066/onetruth/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/tianya066/onetruth/releases"><img src="https://img.shields.io/badge/version-0.13.3-blue" alt="version"></a>
  <a href="https://pypi.org/project/onetruth/"><img src="https://img.shields.io/pypi/v/onetruth" alt="PyPI"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.11%2B-3776AB" alt="python"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="license"></a>
  <a href="https://modelcontextprotocol.io"><img src="https://img.shields.io/badge/MCP-ready-6E56CF" alt="MCP"></a>
  <a href="https://tianya066.github.io/onetruth/"><img src="https://img.shields.io/badge/docs-online-0891B2" alt="docs"></a>
</p>

<p align="center">
  开源、自托管、项目无关的<strong>可审计测试平台</strong>。<br>
  需求 / 接口文档 → 用例 → 执行 → <strong>七态判定</strong> → 证据 → 报告 → 上线建议，一条链走到底。
</p>

**主打场景：API + Web 的可审计回归测试。** 需求或接口文档进来，用例、执行、七态判定、证据、报告一条链走到底，每条结论都能回算到证据。其他端（H5、小程序、原生 App、性能、安全、无障碍）是同一台账上的扩展接入，成熟度如下表，不夸大、不冒充。

<p align="center">
  <img src="docs/assets/demo.svg" alt="ONE TRUTH 60 秒演示：init → run --demo → 七态报告" width="920">
</p>

> 终端录制（真实运行输出）：[docs/assets/demo.cast](docs/assets/demo.cast)，可用 `asciinema play docs/assets/demo.cast` 回放。
> 完整案例解读：[docs/CASE_STUDY.md](docs/CASE_STUDY.md)——七态判定如何拦下「假通过」。

### 能力成熟度

| 端 / 领域 | 状态 | 说明 |
|---|---|---|
| API / 微服务 | ✅ | 标准库实现，零第三方运行时依赖 |
| Web | ✅ | Playwright + 定位降级链 |
| H5 | ✅ | iPhone / Android / Tablet 设备档案（触屏 + 移动视口） |
| 原生 Android APP | 🧪 可接入 | Appium + UiAutomator2 + adb；无设备时标记 `NOT_RUN` |
| 原生 iOS APP | 🧪 可接入 | Appium + XCUITest + macOS/Xcode；当前 Windows 不执行真机回归 |
| 数据库 | ✅ 只读 | 语法白名单 + 关键字扫描 + `mode=ro` 三层保证 |
| 安全测试 | ✅ 非破坏性 | 13 项检查，强制授权范围门禁 |
| 可访问性 | ✅ 静态 + 浏览器 | 静态 6 条；浏览器级测对比度、`tabindex`、`aria-hidden`，可选 axe-core |
| 微信小程序 | ✅ 已打通 | 官方 `wechatide` Skills（53 个工具），真机验证过开窗口 + 截图 |
| 性能 | ✅ 已接入 | k6 阈值判定进七态；缺 k6 记 `NOT_RUN` |
| 跨端串联 | ✅ | `ott chain`：上一步的结果喂给下一步（`save` / `{{var}}`） |
| 团队协作 | ✅ | `ott serve`：只读 / 上报双令牌 + HTML 报告站 + 审计日志 |


---

## 为什么是它

大多数测试工具止步于「跑完了，绿了」。真正让人加班的是这几件事：

| 你遇到的 | OTT 的做法 |
|---|---|
| 用例跳过了，报表上却是绿的 | **七态判定**，`BLOCKED / NOT_RUN` 不进通过率分母 |
| 接口返回 200 就算通过 | 断言必须含业务码、状态推进、**数据库回读** |
| 报告数字对不上 | 报告**从台账渲染**，每个数字可逐条回算 |
| 缺陷找不到出处 | 每条用例带 `anchor`，能回到原文「第几节第几行」 |
| AI 说「已验证」但拿不出证据 | **agent 不能写判定**，判定由断言与证据产生 |
| 全量回归两小时，最后只跑冒烟 | **智能回归**只跑该跑的，并列出「没跑什么」 |

---

## 适合谁 / 不适合谁

**适合你，如果：**
- 你做 API / Web 回归测试，报告要能被复核：每条通过都要有断言和证据，不接受一片假绿
- 你的用例会跳过、会阻塞，你需要它们如实出现在报告里，而不是被通过率吞掉
- 你在用 AI 写测试，但不信任 AI 自报「已验证」，要判定由断言与证据产生
- 你想要零第三方运行时依赖、自托管、数据不出自己机器的测试台账

**不适合你，如果：**
- 你只需要一个跑用例的执行器，不关心证据链和报告可回算性——pytest / Playwright 本身就够了
- 你的主战场是原生 App 真机回归或大规模性能压测——OTT 对这两端是「可接入」，不是主力
- 你需要云端托管、多人实时协作的 SaaS——OTT 是自托管工具，团队协作是只读报告站 + 审计日志

---

## 60 秒上手

```bash
pip install onetruth
ott init demo
ott run --demo --expect-fail
```

内置示例服务**故意带 3 个已知缺陷**，所以你看到的是一份「有红有黄」的真实报告，而不是一片假绿：

```
PASS=3   FAIL=1   BLOCKED=1   NOT_RUN=1   OBSERVATION=1
业务通过率 60.0%（分母 = PASS + FAIL + OBSERVATION）
```

用一句话驱动整条流程：

```bash
ott do "跑一次冒烟并给我结论" --demo
```

**没有模型也能跑完**（走规则回路）；配了模型，agent 会自己决定下一步并给出更细的根因。

---

## 七态判定

| 状态 | 含义 | 进通过率分母 |
|---|---|---|
| `PASS` | 有真实断言且本次通过 | ✅ |
| `FAIL` | 断言失败 | ✅ |
| `OBSERVATION` | 可复现，但业务口径未裁决 | ✅（单列） |
| `BLOCKED` | 前置数据 / 权限 / 环境 / 授权不满足 | ❌ |
| `NOT_RUN` | 显式跳过，**不等于缺陷已修** | ❌ |
| `NON_DEFECT` | 经裁决确认是预期行为 | ❌ |
| `KNOWN_GAP` | 已登记的已知缺口 | ❌ |

全域跳过时通过率显示 **`N/A`** —— 不是 0%，也不是 100%。

---

## 能力地图

各端成熟度见顶部[能力成熟度](#能力成熟度)表。

```bash
ott caps          # 你的机器上哪个端能用、为什么不能用
```

---

## 一份用例，多端执行

同一个业务规则只写一次，编译到各端，结果合并进同一份报告：

```bash
ott run-unified examples/unified-demo.json --demo
```

```
统一执行 …：PASS=6，FAIL=1；通过率 85.7%（7 个投影）
端：api、db、h5、perf、web
```

同一条「已归档任务不允许编辑」在 **api** 判 FAIL、在 **web / h5** 判 PASS——
这种跨端差异正是最该被看见的事实，而不是藏在两份报告里。

详见 [docs/UNIFIED_CASES.md](docs/UNIFIED_CASES.md)。

### UI / 原生 APP 运行

```bash
# Web / H5 自动采集截图、console/page error、网络失败
ott run-unified examples/unified-demo.json --targets web,h5

# Trace 默认关闭（可能包含页面快照与输入内容）；需要回放时显式开启
ott run-unified examples/unified-demo.json --targets web --capture-trace

# 原生 Android：需 adb、已启动 Appium Server、UiAutomator2、授权设备/模拟器
appium --address 127.0.0.1 --port 4723
ott run-unified examples/unified-app-demo.json --targets app-android --udid DEVICE_SERIAL
```

原生 App 用例优先用 `accessibility_id` / `resource_id` 定位；写操作要提供回读断言。
默认不清 App 数据；安装 APK/IPA 需在用例中显式设置 `allow_install: true`。
当前工作机没有 `adb` / Appium，因此原生真机执行会诚实标为 `NOT_RUN`；协议模拟测试验证了适配器交互，**不等于真机验收**。

---

## 跑完之后

**看变化**（修复了什么、坏了什么）：

```bash
ott diff            # 最近两次
ott diff --strict   # 有回归就非零退出，可做 CI 门禁
```

```
结论：无回归，仍有 2 条未通过
回归 / 修复 / 仍未通过 / 状态变化 / 新增 / 消失
```

**给团队看**：

```bash
ott serve           # 只读 / 上报双令牌 + 审计日志，默认只监听 127.0.0.1
```

详见 [docs/RUNS.md](docs/RUNS.md) 与 [docs/TEAM_SERVER.md](docs/TEAM_SERVER.md)。

---

## 命令

按用途分组，完整参数见 `ott <command> --help`。

### 接入

| 命令 | 作用 |
|---|---|
| `ott doctor [--json]` | 环境体检：可用 / 降级 / 阻断，每项给**当前平台**的安装命令 |
| `ott init demo` | 初始化带已知缺陷的示例项目 |
| `ott ingest <path>` | 摄取需求（md/txt/docx）或接口（OpenAPI json/yaml） |
| `ott status [--json]` | 一屏看：来源、用例、最近运行、安全扫描、追溯链 |

### 生成与执行

| 命令 | 作用 |
|---|---|
| `ott casegen [--depth] [--accept]` | 生成用例草稿；`--accept` 评审后入库 |
| `ott run [--demo] [--base-url] [--workers N]` | 执行并落证据；`--workers` 只并行读用例，写用例串行 |
| `ott web --demo` / `ott h5 --demo` | Web / H5 端执行 |
| `ott db --demo` | 数据库只读断言 |
| `ott locator --demo` | 定位降级链验证（离线，不需要浏览器） |
| `ott compile <cases>` | 把统一用例编译成各端原生用例（只看计划） |
| `ott run-unified <cases>` | **一份用例跨端执行**，合并成一份台账 |
| `ott chain <file>` | **跨端串联**：上一步的结果喂给下一步 |

### 判定与报告

| 命令 | 作用 |
|---|---|
| `ott report [--print]` | 从台账渲染报告 |
| `ott trace` | 断链检查：无用例来源 / 无证据 PASS / 写操作无 readback，一律报错退出 |
| `ott diff [--base] [--head]` | 对比两次运行：修复 / 回归 / 仍未通过 / 新增 / 消失 |
| `ott do "<目标>"` | 测试 agent：AI 选动作，台账定真值 |
| `ott serve` | 团队报告服务（只读 / 上报令牌 + 审计日志） |

### 安全与质量

| 命令 | 作用 |
|---|---|
| `ott secure` | 非破坏性安全测试（必须声明授权范围） |
| `ott a11y` | 可访问性静态检查（6 条规则） |
| `ott a11y --url <url>` | 浏览器级审计（对比度 / tabindex / aria-hidden；设 `ONETRUTH_AXE_PATH` 可加载 axe-core） |
| `ott mp [--project <path>]` | 小程序前置检查：wechatide Skill、登录态、待授权任务 |
| `ott perf --demo` | 性能测试（k6；缺则 `NOT_RUN`） |
| `ott app <file>` | **APP 用例静态校验**：不启动模拟器，检查绑定、动作、写回读与坐标禁令 |

### AI

| 命令 | 作用 |
|---|---|
| `ott predict` | 缺陷风险预测（每条分数带依据） |
| `ott logs <file>` | 日志模板聚类 + 异常检测 |
| `ott data` | 合成测试数据（seed 可复现） |
| `ott review <file> [--ai]` | 需求 / 计划 / 代码 diff 结构化评审 |
| `ott regress --changed <paths>` | 智能回归范围推荐 |
| `ott skillopt <prompt>` | 验证门控的提示词优化 |

### 治理

| 命令 | 作用 |
|---|---|
| `ott eval` | 自检：文档 / 提示词 / 用例不变式 / skill 结构 |
| `ott site` | 生成静态文档站点（零依赖） |

---

## 三条不可越过的线

> 工具的价值不只在它能做什么，更在它**拒绝**做什么。

**1. AI 不判 PASS/FAIL。**
Agent 只能选择动作（ingest / casegen / run / triage / report / secure / finish），判定由 `runner` 依据断言与证据产生。
理由：模型会用措辞伪造通过，而且听起来很像真的。

**2. 没有证据就不算通过。**
每条 PASS 必须有对应证据；没有证据的 PASS 会被 `ott trace` 报成断链并退出非零。这不是建议，是命令返回值。

**3. 没有授权范围就不扫描。**
安全测试必须声明 scope：`authorized: true` + 目标白名单 + 未过期。缺一项直接拒绝执行。
能证明自己在什么范围内工作，比能扫多少更重要。

---

## 架构

<p align="center">
  <img src="docs/assets/architecture.svg" alt="architecture" width="860">
</p>

```
输入        需求文档 / OpenAPI / 日志 / 数据库 / 授权范围
              ↓
摄取        带 anchor 的需求点（可回到原文第几节第几行）
              ↓
生成 + 评审  规则草稿（AI 可选）→ 人工评审 → 入库
              ↓
执行        API / Web / H5 / DB 只读 / 小程序 / 性能 / 安全 / 可访问性
              ↓
判定        七态归类 + 证据落盘 + 台账单一真源
              ↓
输出        报告（可回算）→ 运行对比 → 团队报告站 → 上线建议（三选一）
```

执行器是插件式的：新增一个端只需实现 `available()` + `run_cases()`，缺工具时返回 `NOT_RUN` 并写明原因。
详见 [docs/MULTI_TARGET.md](docs/MULTI_TARGET.md)。

---

## 接入 AI 客户端

### MCP（任何客户端通用）

```bash
ott-mcp        # stdio server
```

**9 个工具**（`ott_doctor` `ott_ingest` `ott_casegen` `ott_run` `ott_triage` `ott_report` `ott_trace` `ott_do` `ott_secure`）
**3 个资源**（`ott://status`、`ott://report/latest`、`ott://security/latest`）
**3 个提示模板**（冒烟 / 草稿评审 / 失败归因）。

```json
{
  "mcpServers": {
    "onetruth": { "command": "ott-mcp", "args": [] }
  }
}
```

### Skills

| skill | 触发 |
|---|---|
| `ott-onboard` | 「这个项目能不能测」→ 识别端、体检、建议首批用例 |
| `ott-casegen` | 「根据需求生成用例」→ 草稿 + 待确认项 |
| `ott-triage` | 「这条为什么失败」→ 根因候选 + 下一步 |
| `ott-release-advice` | 「能不能发」→ 三选一结论 + 前置条件 |

### 模型配置（可选）

```bash
# 本地模型
ollama pull qwen2.5:7b
export ONETRUTH_LLM_BASE_URL=http://127.0.0.1:11434/v1

# 或任意 OpenAI 兼容端点
export ONETRUTH_LLM_BASE_URL=https://api.openai.com/v1
export ONETRUTH_LLM_API_KEY=sk-...
export ONETRUTH_LLM_MODEL=gpt-4o-mini
```

不配置时 `ott doctor` 显示「AI 未启用：手工模式」，其余功能全部可用。

---

## 安装与部署

| 方式 | 命令 |
|---|---|
| PyPI 安装 | `pip install onetruth` |
| 最新开发版 | `pip install git+https://github.com/tianya066/onetruth.git` |
| 隔离环境 | `pipx install onetruth`（发布 PyPI 后） |
| Docker | `docker build -t onetruth/ott . && docker run --rm -v "$PWD:/work" onetruth/ott doctor` |
| 开发 | `git clone … && pip install -e . && ott doctor` |

缺什么工具，`ott doctor` 会给出**当前平台**的安装命令（winget / brew / apt）。
完整说明见 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)。

---

## 文档

在线文档站：`ott site` 本地生成，或访问 GitHub Pages（开启后自动部署）。

CI 包含 ruff lint（`ruff check src tests`）、单元测试与覆盖率报告（输出在 Actions 的 job summary）、真实 Postgres 集成测试和 Docker 构建。

| 文档 | 内容 |
|---|---|
| [docs/INDEX.md](docs/INDEX.md) | 文档站首页 |
| [docs/CASE_STUDY.md](docs/CASE_STUDY.md) | 使用案例：内置 demo 如何被七态判定拦下假通过 |
| [docs/PRD.md](docs/PRD.md) | 产品定义、范围、验收标准 |
| [docs/ADR.md](docs/ADR.md) | 关键设计决策与备选方案 |
| [docs/DATA_MODEL.md](docs/DATA_MODEL.md) | 数据模型与不变式 |
| [docs/MULTI_TARGET.md](docs/MULTI_TARGET.md) | 多端适配、定位降级链、新增端步骤 |
| [docs/APP_TESTING.md](docs/APP_TESTING.md) | Web/H5 证据、Appium Android/iOS 原生测试 |
| [docs/UNIFIED_CASES.md](docs/UNIFIED_CASES.md) | 统一用例：一份用例编译到多端、缺口语义 |
| [docs/CHAINS.md](docs/CHAINS.md) | 跨端串联：变量捕获与传递 |
| [docs/TEAM_SERVER.md](docs/TEAM_SERVER.md) | 团队报告服务：令牌权限、接口、审计 |
| [docs/RUNS.md](docs/RUNS.md) | 并发调度与两次运行对比 |
| [docs/CI_TEMPLATES.md](docs/CI_TEMPLATES.md) | GitHub Actions / GitLab CI 模板与退出码语义 |
| [docs/MINIPROGRAM.md](docs/MINIPROGRAM.md) | 微信小程序：wechatide Skills、pending/taskId、实测坑 |
| [docs/PERFORMANCE.md](docs/PERFORMANCE.md) | 性能测试：k6 阈值判定与结果口径 |
| [docs/SECURITY_TESTING.md](docs/SECURITY_TESTING.md) | 安全测试授权模型与检查项 |
| [docs/DB_ASSERTIONS.md](docs/DB_ASSERTIONS.md) | 数据库只读断言 |
| [docs/ACCESSIBILITY.md](docs/ACCESSIBILITY.md) | 可访问性规则 |
| [docs/AI_CAPABILITIES.md](docs/AI_CAPABILITIES.md) | AI 能力、边界与前沿跟踪 |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | 安装、环境、Docker、CI |
| [docs/VERSIONING.md](docs/VERSIONING.md) | 版本策略与发布流程 |
| [docs/RELEASE_NOTES.md](docs/RELEASE_NOTES.md) | **二十四个版本的对外说明** |
| [docs/HOMEPAGE.md](docs/HOMEPAGE.md) | 官网 / 落地页文案母本 |

```bash
ott site --out site --open     # 本地生成并打开文档站（零依赖）
python scripts/preview_site.py # 用 Chromium 截图验收桌面 / 移动端
```

---

## 路线图

见 [ROADMAP.md](ROADMAP.md)。下一步优先级：

1. **Postgres 真实验证** —— 适配器已写，但本机没有实例，只能算「代码就绪」
2. **证据级对比** —— 当前只对比判定与原因，还没对比截图与响应体
3. **陌生项目试跑** —— 前面所有版本都用自己的 demo 验证，需要一次真实打磨

## 参与

见 [CONTRIBUTING.md](CONTRIBUTING.md)。

- 示例数据请使用中性领域（任务 / 文章 / 短链接），**不要提交任何真实业务数据**；
- 任何让 `BLOCKED / NOT_RUN` 变成 `PASS` 的改动一律拒绝；
- 新增运行时会读取的文件，必须同时加入 `package-data` 并补一条「随包发布」测试。

## License

[MIT](LICENSE)
