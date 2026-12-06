# ROADMAP

## 原则

每个版本只加一件事，且必须可验收。宁可窄而实，不要宽而空。

## v0.1 · 骨架与真值（已完成）

- 七态判定、证据链、报告从台账渲染、断链检查、agent（规则 + AI）、MCP、4 个 skill。

## v0.2 · 安全基线（已完成，与多端并行）

- [x] `ott secure`：13 项非破坏性检查。
- [x] 授权范围门禁：`authorized` / `targets` 白名单 / `expires` / prod 拒绝主动探测。
- [x] 误报控制：catch-all 基线比对、IDOR 永远为 OBSERVATION。
- [x] MCP 工具 `ott_secure` 与 agent 动作 `secure` 同受门禁约束。
- [ ] 业务逻辑漏洞：越权矩阵、状态机绕过（需要专用用例，不在通用扫描内）。

## v0.2 · 多端

- [x] Web：Playwright 适配器 + Locator 降级链 + 离线 DOM 验证（v0.4）
- [ ] H5 视口 / 触摸事件专项
- 微信小程序：`miniprogram-automator`（9420），前置检查进 doctor。
- Android：Appium / uiautomator2，真机 logcat 进证据。
- [x] 统一 Locator DSL：`testid → role+name → text → css → visual → coordinate`，写操作禁止降级到坐标
- [ ] 验收：同一份用例改 `target` 即可在 Web 与 H5 跑通

## v0.3 · 只跑该跑的

- 文档改版 → 条款级 diff → 受影响用例标 `stale` → 最小回归集。
- flaky 识别：同用例结果不一致 → 标 `FLAKY` 隔离，不进通过率分母。
- 失败三分：product / env / data / test / flaky / unknown。

## v0.4 · 契约回归

- 必填、枚举、类型、错误码变化 → 自动生成四类用例。
- 契约漂移单列为 `contract_drift`，不混进业务缺陷。
- 契约超过 N 天未刷新 → 写操作用例强制拦截。

## v0.5 · 质量面扩展

- 性能（k6）结果进同一台账。
- 可访问性（axe-core）作为独立断言类型。
- 安全被动扫描作为可选适配器。

## v0.6 · 团队

- Postgres 存储、并发调度、权限、审计日志、报告分享链接、Allure 兼容导出。

## 长期

- 插件市场雏形：适配器与断言包可独立发布。
- 与 IDE / AI 客户端深度集成（MCP 已就位）。
