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

- [x] H5 适配器：iPhone / Android / Tablet 设备档案，触屏 + 移动视口
- [x] 数据库只读断言：三层只读保证（语法白名单 / 关键字扫描 / mode=ro）
- [x] 可访问性静态检查：6 条规则，可作 CI 门禁
- [x] 小程序前置探测：9420 + automator，缺则 BLOCKED 并给清单
- [ ] 性能（k6）结果进同一台账（v0.6）
- [ ] 可访问性 axe-core 全量规则（需真实浏览器，v0.6）
- [ ] 小程序执行桥接（Node miniprogram-automator，v0.6）

## v0.6 · 团队

- [x] **AI 能力线（v0.6 提前交付）**：缺陷预测、日志分析、测试数据构造、结构化评审、AI 评审增强、智能回归推荐、SkillOpt
- [x] **v0.8**：微信小程序（wechatide Skills）+ 性能 k6
- [x] **v0.9**：统一用例层（一份用例编译到多端，合并一份台账）
- [x] **v0.10**：跨端串联、浏览器级可访问性、团队报告服务
- [ ] Postgres 存储（接口已就绪，需 psycopg 与实例验证）
- [x] 并发调度（v0.11）
- [x] Web/H5 每用例截图、错误日志、可选 Playwright Trace（v0.12 开发中）
- [x] 原生 Android/iOS Appium 适配器与协议模拟测试（v0.12 开发中；真机 CI 仍待接入）

## v0.7 · 团队

- Postgres 存储、并发调度、权限、审计日志、报告分享链接、Allure 兼容导出。

## 长期

- 插件市场雏形：适配器与断言包可独立发布。
- 与 IDE / AI 客户端深度集成（MCP 已就位）。
