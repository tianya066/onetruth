# Release Notes · ONE TRUTH

> 面向使用者的版本说明。技术细节见 [CHANGELOG.md](../CHANGELOG.md)，规划见 [ROADMAP.md](../ROADMAP.md)。
> 当前最新：**v0.13.3**（2026-12-09）

---

## 一句话回顾

从 v0.1 到 v0.6，这个项目只做了一件事：**把「测试通过」从一个说法，变成一个可以被审计的事实。**

每一版都围绕同一条主线推进：先立判定纪律，再扩执行能力，最后让 AI 参与但不越权。

---

## v0.13.3 · 文档追上代码（2026-12-09）

能力早就有了，文档还停在半年前——这是这次修的东西。

- 文档站首页重写：`pip install onetruth`、完整能力地图、最近更新、正确的导航
- 安装命令全站统一，git 安装降为「最新开发版」
- 发布流程增加硬性检查：`README.md` / `README.en.md` / `docs/INDEX.md` 三项必须与版本同步，且发版后要**实际打开线上站点**核对

> 构建成功不等于页面正确。这次就是靠打开线上首页才发现它还写着「性能：计划中」。

---

## v0.13.2 · 上架 PyPI（2026-12-09）

```bash
pip install onetruth
```

不用再从 git 装了。

- PyPI 项目：<https://pypi.org/project/onetruth/>
- 已配置 **Trusted Publishing**（GitHub OIDC）：推 `v*` tag 自动发布，仓库里不存长期 token
- 已在干净虚拟环境中验证 `pip install onetruth` → `ott --version` → `0.13.x`

发布流程本身也验证了一遍：这个版本就是通过 Trusted Publishing 自动上传的。

---

## v0.13.1 · 把发布这一步也自动化（2026-12-09）

新增 PyPI 发布流水线：`release.yml` 里多了一个 `publish-pypi` job，用 **Trusted Publishing（OIDC）**，仓库里不存任何长期 token。

它由仓库变量 `PYPI_TRUSTED_PUBLISHER=enabled` 控制。没配置时 job 跳过而不是失败——一个还没准备好的步骤，不该让每次发版都变红。

### 配置一次（仓库所有者）

1. pypi.org → Publishing → Pending publisher
2. Owner `tianya066`、Repository `onetruth`、Workflow `release.yml`、Environment `pypi`
3. 仓库 Settings → Variables 增加 `PYPI_TRUSTED_PUBLISHER=enabled`

之后推 `v*` tag 自动发布。

### 顺便记一个坑

有效的 PyPI token 形如 `pypi-AgEIcHlwaS5vcmc...`，**100+ 字符**。长度明显偏短、或前缀是 `pypi_` 的，上传会返回 `403 Invalid or non-existent authentication information`。这个错误不会告诉你是 token 格式问题，只会说认证失败。

---

## v0.13 · 交出去之前，先自己用一遍（2026-12-09）

> 主题：**CI 模板、英文入口、真实 Postgres——三件都是「别人要用」才暴露的问题。**

### CI 模板：复制就能接

`ci-templates/github-actions.yml` 与 `ci-templates/gitlab-ci.yml`，做四件事：
装 OTT → 打印环境 → 跑统一用例 → `ott trace` 查断链 → 上传证据。

配套文档写清了一个最容易搞错的点：**BLOCKED / NOT_RUN 故意不让构建变红**。缺浏览器、缺 k6 属于环境问题，不该让业务提交背锅；但它们必须出现在报告里，不许消失。

### 英文 README

`README.en.md`，与中文版同结构。开源项目第一屏决定别人是否继续看下去。

### 真实 Postgres：抓到一个只有真库才会暴露的 bug

之前 Postgres 存储只写过代码、没连过真库。这次在本机 WSL 里起了 PostgreSQL 17.12 实测，发现：

**重复上报同一个 `run_id` 时，`total` / `pass_rate` / `counts` 不会更新。**

原因是 `ON CONFLICT DO UPDATE` 只写了 `summary = EXCLUDED.summary`，漏了其余列。文件存储每次整份覆盖，所以这个 bug 在默认配置下永远看不到。

已修复，并加了 6 项真实 Postgres 集成测试；CI 用 `postgres:16` service 容器跑同一组测试，不再依赖「我本机能连」。

---

## v0.12.2 · 把真实原因还给你（2026-12-09）

修一个会把人带偏的误报：`ott caps` 曾把「Appium Server 没启动」写成「adb 未安装」。

原因是能力矩阵用 `shutil.which("adb")` 判断 adb，绕过了新加的 `ONETRUTH_ADB_PATH`；一旦你配了模拟器自带的 adb，它依然认为你没有 adb，于是把真实阻塞点覆盖掉。

现在按真实顺序报告第一个阻塞项：**Appium 二进制 → Server → adb → driver → 设备**，不再二次改写。

排查时最怕的不是报错，是报错指向错的地方。

---

## v0.12.1 · 没设备也能先把用例查对（2026-12-09）

> 主题：**能静态查出来的错误，不要留到真机上才发现。**

```bash
ott app examples/unified-app-demo.json
```

不启动模拟器、不连接 Appium，就能查出：

- Android 缺 `package`/`activity`、iOS 缺 `bundle_id`
- 占位符没替换（`[APP_PACKAGE]` 这类不会被当成合法值）
- `expect_text`/`expect_value` 忘了写 `value`
- 写操作没有 `readback`，或写完没有回读断言
- 写操作只有坐标

末尾只读探测 adb / Appium CLI / Appium Server 是否就绪，同样不启动任何程序。
配合 `ONETRUTH_ADB_PATH`，模拟器自带的 adb 不用进全局 PATH 也能用。

---

## v0.12 · UI 留证据，APP 接得上（2026-12-07）

> 主题：**UI 通过必须带截图，原生 APP 缺设备就如实说。**

### Web / H5：每条用例带截图证据

```bash
ott run-unified examples/unified-demo.json --targets web,h5
```

截图（含 SHA256）、console 错误、页面异常、网络失败自动留证。
Playwright Trace 默认关闭——它可能包含页面快照与输入内容；需要回放时显式开启：

```bash
ott run-unified examples/unified-demo.json --targets web --capture-trace
```

### 原生 Android / iOS APP：Appium

```bash
appium --address 127.0.0.1 --port 4723
ott run-unified examples/unified-app-demo.json --targets app-android --udid DEVICE_SERIAL
```

- `click / tap / fill` 默认视为写操作：必须声明 `readback` 并在写入后放一条 `expect_text / expect_visible / expect_value` 回读断言；只靠坐标的写操作直接 `BLOCKED`。
- 默认不清 App 数据；安装 APK/IPA 需在用例中显式 `allow_install: true`。
- 缺 adb / Appium / 设备时记 `NOT_RUN` 并写明缺什么，不伪造结果。

**当前边界**：协议层已用本地模拟 Appium 服务完整验证；本机无 Android 设备、无 iOS/macOS 环境，**真机验收尚未完成**，需要接入模拟器或测试节点。

### 顺手修掉的两个判定失真

- Web `expect_visible`：原来检查元素存在，隐藏但留在 DOM 里的元素会误判 PASS；现在查真实可见性。
- Appium 写操作门禁：原来只在用例标 `write: true` 时检查，导致带该标记的用例把所有步骤都当写步骤；现在按动作类型判定。

---

## v0.11 · 跑得快，也看得懂（2026-12-07）

> 主题：**并发只并行安全的那部分；对比要说人话。**

### 并发：只并行读

```bash
ott run --workers 4
```

写用例永远串行——不是为了保守，是因为两个写用例并行会互相破坏回读结果。
结果仍按原始顺序归位，报告不会跳来跳去。

### 对比：六类结论

```bash
ott diff            # 最近两次
ott diff --strict   # 有回归就红
```

回归 / 修复 / 仍未通过 / 状态变化 / 新增 / 消失。

两个刻意的措辞：

- **「仍未通过」而不是「仍失败」**——`BLOCKED` 是没能判定，不是坏代码；
- **「消失的用例不等于修好了」**——可能是删了，也可能是没跑到。

---

## v0.10 · 从「验证」到「运营」（2026-12-07）

> 主题：**一条链路、一只真浏览器、一个团队入口。**

### 跨端串联

```bash
ott chain examples/chain-demo.json --demo
```

API 创建任务 → 捕获 `task_id=3` → API 回读 → 页面 `/tasks/3` 断言 id 出现。
三步全 PASS。首个非 PASS 步骤即停止，因为后续步骤依赖它。

### 浏览器级可访问性

```bash
ott a11y --url http://127.0.0.1:8080/a11y
```

真实渲染下测对比度（1.54:1 被抓住）、正数 tabindex、aria-hidden 内可聚焦。
设置 `ONETRUTH_AXE_PATH` 指向 axe.min.js 可启用完整规则集——**不联网下载**。

### 团队报告服务

```bash
ott serve
```

只读令牌 / 上报令牌、HTML 报告站、审计日志、默认只监听回环。
匿名 401、viewer 可读不可写、reporter 可上报——三种情况都实测过。

---

## v0.9 · 统一用例（2026-12-07）

> 主题：**一个规则，写一次，验所有端。**

到 v0.8，每一端都能跑了，但用例还是各写各的：同一个业务规则要在四个文件里重复四遍。
v0.9 把它变成「写一次，编译到各端，合并成一份台账」。

```bash
ott run-unified examples/unified-demo.json --demo
```

```
PASS=6，FAIL=1；通过率 85.7%（7 个投影）
端：api、db、h5、perf、web
```

同一条「已归档任务不允许编辑」：**api 判 FAIL，web / h5 判 PASS**。
这个跨端差异正是最该被看见的事实。

两条语义值得记住：

- **没声明的端不是缺口**——它本来就不在 scope 里；
- **显式要求但没绑定的端是缺口**——判 `NOT_RUN` 并写明原因，绝不静默跳过。

---

## v0.8 · 多端补齐（2026-12-07）

> 主题：**最后一端，和一直被推迟的那一项。**

### 微信小程序：改用官方 Skills

不再自己封装自动化协议，改为桥接微信开发者工具官方的 `wechatide` Skills：

- 自动解析 `tools.yaml`（53 个工具），**工具名和参数强校验**，不猜 schema；
- 需要人操作的动作返回 `pending + taskId`，判 `BLOCKED` 并提示去授权；
- 本机实测：打开真实小程序项目（`winId=s1`）、截图 319×691 成功。

接入踩到的坑（都写进文档）：工具 id 与官方文档页不一致、`wait` 单位是秒且上限 10、截图实际是 JPEG、`tools.yaml` 其实是 JSON。

### 性能：k6 进七态

- 声明式场景 → k6 脚本，阈值判定 → 七态；
- **优先采信 k6 自己的 thresholds**（`true` = 击穿，对应退出码 99），不自己重算；
- 缺 k6 全部 `NOT_RUN` 并给安装命令。

本机装 k6 v2.4.0 实测：正常阈值 `PASS`；把阈值改成 `p(95)<0.0001` 后 `FAIL`。

---

## v0.7 · 静态文档站（2026-12-07）

> 主题：**文档本身也要能跑。**

- `ott site`：零依赖静态站点生成器（自带 Markdown 子集渲染，不需要 Node / Vite / Jekyll）。
- 12 个页面：首页、版本说明、安装部署、产品定义、架构决策、数据模型、多端、安全、数据库、可访问性、AI、版本策略。
- 站内导航、页内目录、客户端搜索、深浅色自适应、移动端适配。
- GitHub Pages 自动部署（`pages.yml`）：推送 `docs/` 即发布。
- 视觉验收：用 Chromium 实际渲染截图检查桌面与移动端，不只看 HTML 是否生成。

---

## v0.6 · AI 能力线（2026-12-07）

> 主题：**AI 是加速器，不是裁判。**

| 能力 | 命令 | 说明 |
|---|---|---|
| 缺陷预测 | `ott predict` | 失败率、不稳度、写操作、阻塞、最近失败 → 风险分，每条附依据 |
| 日志分析 | `ott logs` | 模板聚类，检测新模板、放大、错误级、单模板垄断 |
| 数据构造 | `ott data` | seed 可复现；邮箱用 example.com，手机号用测试段 |
| 结构化评审 | `ott review` | 需求 / 测试计划 / 代码 diff，规则先行 |
| AI 评审 | `ott review --ai` | 必须带原文引用，否则丢弃；永远标「待确认」 |
| 智能回归 | `ott regress` | 直接相关 + P0 冒烟 + 历史高风险（≥40） |
| SkillOpt | `ott skillopt` | 验证分不严格提升就拒绝改提示词 |

**这一版最重要的不是加了 7 个命令，而是三条边界：**

1. AI 不判 PASS/FAIL；
2. AI 发现没有原文引用就不算数；
3. 改提示词必须过评测集，且不能删除硬规则。

---

## v0.5 · 数据与体验（2026-12-07）

> 主题：**看不见的两个质量维度。**

- **数据库只读断言**：语法白名单 + 写关键字扫描 + SQLite `mode=ro`，三层叠加。
  示例里那条 `DELETE FROM users` 必须是 `BLOCKED`——它 PASS 了才说明门禁坏了。
- **可访问性检查**：6 条规则。缺标签的控件，往往正是定位链里只能靠坐标点的那个——
  修可访问性和让测试更稳定，是同一笔投入。
- **H5 适配器**：iPhone / Android / Tablet 设备档案，触屏 + 移动视口。
- **小程序探测**：9420 + automator 真实探测，缺则 `BLOCKED` 并给逐条清单。

---

## v0.4 · 多端第一块（2026-12-07）

> 主题：**先证明规则，再证明页面。**

- **Locator 降级链**：`testid → role+name → text → css → visual → coordinate`
- **降级必须留痕**：命中哪级、跳过哪些，全部写进证据。
- **写操作封顶在 `visual`**：只剩坐标可用直接 `BLOCKED`——点错按钮不可逆。
- **离线 DOM**：不装浏览器也能验证整条链，规则本身可测。

真实 Chromium 验证：6 PASS + 1 BLOCKED（写操作拒绝坐标）。

---

## v0.3 · 工具化与部署（2026-12-07）

> 主题：**让别人能装上、能看懂、能自己修。**

- `ott doctor --json`：机器可读体检，每项给**当前平台**的安装命令（winget / brew / apt）。
- `ott status`：一屏看来源、用例、最近运行、安全扫描、追溯链。
- `ott eval`：自检文档、提示词结构、用例不变式、skill 结构。
- **MCP resources + prompts**：3 个资源、3 个提示模板、`structuredContent`。
- **部署资产**：Dockerfile（多阶段、非 root）、compose、Makefile、devcontainer、安装脚本。

---

## v0.2 · 安全基线（2026-12-07）

> 主题：**没有授权范围就不扫描。**

- `ott secure`：13 项非破坏性检查（响应头、CORS、未鉴权、无效令牌、IDOR、错误泄露、Cookie、危险方法、反射 XSS、报错 SQLi、限流…）。
- **授权门禁**：`authorized` + 目标白名单 + 过期时间 + prod 拒绝主动探测；缺一项直接退出码 4。
- **误报控制**：先请求随机路径建立 catch-all 基线；IDOR 永远是 `OBSERVATION`。

> 这一版的核心不是「能扫」，而是**能证明自己在什么范围内扫**。

---

## v0.1 · 真值骨架（2026-12-07）

> 主题：**不接受没有证据的通过。**

- **七态判定**：`PASS / FAIL / BLOCKED / NOT_RUN / OBSERVATION / NON_DEFECT / KNOWN_GAP`
- **通过率口径**：分母只含 `PASS + FAIL + OBSERVATION`；全域跳过显示 `N/A`。
- **摄取**：md / txt / docx / OpenAPI → 需求点（带 anchor）。
- **用例生成**：规则式草稿 + 待确认项，无模型可用。
- **执行与证据**：HTTP 执行，每步落证据，七态归类。
- **报告**：从台账渲染，数字可回算。
- **断链检查**：三类孤儿报错退出。
- **测试 agent**：AI 选动作、台账定真值；无模型走规则回路；全程 journal。
- **MCP + 4 个 skill**。

---

## 补丁版本

| 版本 | 修了什么 | 教训 |
|---|---|---|
| **v0.6.2** | `evals/` 未随包发布，安装版 `skillopt` 找不到评测集 | 运行时读取的资产必须进 package-data 并有用例守住 |
| **v0.6.1** | CI 在 `ott init demo` 之前跑依赖历史的检查；CLI 在非项目目录抛 `SystemExit` | 步骤顺序也是依赖 |
| **v0.3.1** | `prompts/registry.json` 未打包；安装版自检误把「不适用」当「不合规」 | 同上——这是第一次，v0.6.2 又犯了一次 |

> 三次补丁里有两次是同一个错误：**文件在仓库里存在，但没进包**。
> 现在的做法是：每个运行时会读的目录，都有一条测试断言它随包发布。

---

## 版本节奏

| 版本 | 日期 | 主题 |
|---|---|---|
| 0.1.0 | 2026-12-07 | 真值骨架 |
| 0.2.0 | 2026-12-07 | 安全基线 |
| 0.3.0 | 2026-12-07 | 工具化与部署 |
| 0.3.1 | 2026-12-07 | 打包修复 |
| 0.4.0 | 2026-12-07 | 多端第一块 |
| 0.5.0 | 2026-12-07 | 数据与体验 |
| 0.6.0 | 2026-12-07 | AI 能力线 |
| 0.6.1 | 2026-12-07 | CI 顺序与 CLI 降级 |
| 0.6.2 | 2026-12-07 | 评测集打包 |
| 0.6.3 | 2026-12-07 | README 重构与对外材料 |
| 0.7.0 | 2026-12-07 | 静态文档站 |
| 0.7.1 | 2026-12-07 | 文档站上线与 About 配置 |
| 0.8.0 | 2026-12-07 | 小程序 Skills + k6 性能 |
| 0.9.0 | 2026-12-07 | 统一用例层 |
| 0.10.0 | 2026-12-07 | 跨端串联 + 浏览器a11y + 团队服务 |
| 0.11.0 | 2026-12-07 | 并发调度 + 运行对比 |
| 0.11.1 | 2026-12-07 | README 校准与版本数自检 |
| 0.12.0 | 2026-12-07 | UI 截图证据 + 原生 APP（Appium） |
| 0.12.1 | 2026-12-09 | APP 用例静态校验 + ONETRUTH_ADB_PATH |
| 0.12.2 | 2026-12-09 | 修复能力矩阵误报 adb 未安装 |
| 0.13.0 | 2026-12-09 | CI 模板 + 英文 README + 真实 Postgres 验证 |
| 0.13.1 | 2026-12-09 | PyPI Trusted Publishing 发布流程 |
| 0.13.2 | 2026-12-09 | onetruth 上架 PyPI |
| 0.13.3 | 2026-12-09 | 文档站首页重写与安装命令统一 |

> 一天九个版本听起来夸张，但每个版本都可回滚、都有测试、都有发布产物。
> 后面会放慢节奏：**按能力交付，不按天交付。**

---

## 下一步

见 [ROADMAP.md](../ROADMAP.md)。优先级最高的三件：

1. **小程序执行桥接**（miniprogram-automator）——多端最后一块硬骨头。
2. **性能 k6 进台账**——结果同样走七态，不另开口径。
3. **axe-core 全量规则**——补上静态分析不了的对比度与焦点顺序。
