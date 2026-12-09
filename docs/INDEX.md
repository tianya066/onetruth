# 不接受没有证据的通过

**ONE TRUTH**（简称 **OTT**）是一个开源、自托管、项目无关的**可审计测试平台**。
它把「需求文档 → 用例 → 执行 → 判定 → 证据 → 报告 → 上线建议」做成一条可回溯的流水线。

**No pass without proof.**

```bash
pip install onetruth
ott init demo
ott run --demo --expect-fail
```

内置示例服务带已知缺陷，所以你会看到一份「有红有黄」的真实报告，而不是一片假绿。
`--expect-fail` 让演示的退出码与 CI 解耦：那些失败是被测对象，不是构建错误。

- PyPI：<https://pypi.org/project/onetruth/>
- 源码：<https://github.com/tianya066/onetruth>

## 三句话讲清它是什么

1. **判定是七态的，不是二值的。** 跳过、阻塞、未执行、观察项、已知缺口，各有各的位置，谁也不许冒充通过。
2. **报告是从台账渲染的。** 每个数字都能点回原始请求、响应、回读、截图。
3. **AI 只能选动作，不能写判定。** 模型可以规划、归因、起草，但说「通过」的永远是断言和证据。

## 它解决什么

| 常见问题 | ONE TRUTH 的做法 |
|---|---|
| 用例跳过了，报表上却是绿的 | 七态判定，`BLOCKED / NOT_RUN` 不进通过率分母 |
| 接口返回 200 就算通过 | 断言必须含业务码、状态推进、数据库回读 |
| 报告数字对不上 | 报告从台账渲染，每个数字可逐条回算 |
| 缺陷找不到出处 | 每条用例带 `anchor`，能回到原文「第几节第几行」 |
| AI 说「已验证」但拿不出证据 | Agent 不能写判定，判定由断言与证据产生 |
| 全量回归两小时，最后只跑冒烟 | 智能回归只跑该跑的，并列出「没跑什么」 |
| 跨端结果对不上，散在几份报告里 | 一份用例编译到多端，合并成同一份带「端」列的台账 |

## 能力地图

| 端 / 领域 | 状态 | 说明 |
|---|---|---|
| API / 微服务 | ✅ 可用 | 标准库实现，零第三方运行时依赖 |
| Web | ✅ 可用 | Playwright + 定位降级链，截图与 console/网络失败取证 |
| H5 | ✅ 可用 | iPhone / Android / Tablet 设备档案（触屏 + 移动视口） |
| 原生 Android | 🧪 可接入 | Appium + UiAutomator2 + adb；无设备时 `NOT_RUN` 并说明原因 |
| 原生 iOS | 🧪 可接入 | Appium + XCUITest + macOS/Xcode；Windows 上不执行 |
| 数据库 | ✅ 只读 | 语法白名单 + 关键字扫描 + `mode=ro` 三层保证 |
| 安全测试 | ✅ 非破坏性 | 13 项检查，强制授权范围门禁 |
| 可访问性 | ✅ 静态 + 浏览器 | 静态 6 条；浏览器级测对比度、`tabindex`、`aria-hidden`，可选 axe-core |
| 微信小程序 | ✅ 已打通 | 官方 `wechatide` Skills（53 个工具），真机验证过开窗口 + 截图 |
| 性能 | ✅ 已接入 | k6 阈值判定进七态；缺 k6 记 `NOT_RUN` |
| 跨端串联 | ✅ | `ott chain`：上一步的结果喂给下一步（`save` / `{{var}}`） |
| 团队报告服务 | ✅ | `ott serve`：只读/上报双令牌 + HTML 报告站 + 审计日志 |

```bash
ott caps          # 你的机器上哪个端能用、为什么不能用
```

## 三条不可越过的线

**1. AI 不判 PASS/FAIL。**
Agent 只能选择动作，判定由执行器依据断言与证据产生。模型会用措辞伪造通过，而且听起来很像真的。

**2. 没有证据就不算通过。**
每条 PASS 必须有对应证据；没有证据的 PASS 会被 `ott trace` 报成断链并退出非零。这不是建议，是命令返回值。

**3. 没有授权范围就不扫描。**
安全测试必须声明 scope：`authorized: true` + 目标白名单 + 未过期。缺一项直接拒绝执行。

## 怎么工作

![ONE TRUTH 架构](assets/architecture.svg)

```
输入        需求文档 / OpenAPI / 日志 / 数据库 / 授权范围
              ↓
摄取        带 anchor 的需求点（可回到原文第几节第几行）
              ↓
生成 + 评审  规则草稿（AI 可选）→ 人工评审 → 入库
              ↓
执行        API / Web / H5 / 小程序 / 原生 APP / 性能 / 安全 / 可访问性
              ↓
判定        七态归类 + 证据落盘 + 台账单一真源
              ↓
输出        报告（可回算）→ 运行对比 → 团队报告站 → 上线建议（三选一）
```

每一步都有产物、有门禁、可回放。执行器是插件式的：新增一个端只需实现 `available()` + `run_cases()`，缺工具时返回 `NOT_RUN` 并写明原因。

## 快速开始

| 方式 | 命令 |
|---|---|
| PyPI | `pip install onetruth` |
| 隔离环境 | `pipx install onetruth` |
| 最新开发版 | `pip install "git+https://github.com/tianya066/onetruth.git"` |
| Docker | `docker build -t onetruth/ott . && docker run --rm -v "$PWD:/work" onetruth/ott doctor` |

用一句话驱动整条流程：

```bash
ott do "跑一次冒烟并给我结论" --demo
```

**没有模型也能跑完**；配了模型，agent 会自己决定下一步并给出更细的根因。

## 最近更新

- **v0.13.2** — 上架 PyPI，`pip install onetruth` 可用；Trusted Publishing 自动发布
- **v0.13.0** — CI 模板（GitHub Actions / GitLab CI）、英文 README、真实 Postgres 验证
- **v0.12** — UI 截图证据 + 原生 Android/iOS（Appium）
- **v0.11** — 并发执行、两次运行对比
- **v0.10** — 跨端串联、浏览器级可访问性、团队报告服务

完整演进见[版本说明](RELEASE_NOTES.md)。

## 接下来读什么

- 想先跑起来 → [安装与部署](DEPLOYMENT.md)
- 想接自己的项目 → [多端适配](MULTI_TARGET.md)
- 想测 UI 或原生 APP → [UI 与 APP 测试](APP_TESTING.md)
- 想接进 CI → [CI 集成模板](CI_TEMPLATES.md)
- 想让 AI 参与 → [AI 能力](AI_CAPABILITIES.md)
- 想做安全测试 → [安全测试](SECURITY_TESTING.md)
- 想了解版本演进 → [版本说明](RELEASE_NOTES.md)

## 谁适合用

- **小团队 / 独立开发者**：5 分钟跑通，不需要先搭基础设施。
- **测试工程师**：需要能自证清白的报告，而不是「我测过了」。
- **研发负责人**：需要知道「能不能发、还差什么」。
- **用 AI 写测试的团队**：需要防止 AI 用措辞伪造通过。

## 谁不适合用

- 只想要一个单元测试框架（用 pytest 就够）。
- 没有可观察行为的纯算法库。
- 需要人工签字的合规审计（我们能取证，但结论必须人签）。
