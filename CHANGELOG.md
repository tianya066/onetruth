# Changelog

本文件格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [Unreleased]

## [0.13.3] - 2026-12-09

### Changed
- **文档站首页（`docs/INDEX.md`）重写**：安装命令改为 `pip install onetruth`，能力地图补齐原生 Android/iOS、跨端串联、团队报告服务，新增「最近更新」区块与到 UI/APP 测试、CI 模板的导航。
- **安装命令全站统一**：`docs/HOMEPAGE.md`、`docs/DEPLOYMENT.md`、两个 CI 模板的参数从 `git+https://…` 改为 `pip install onetruth`；git 安装降级为「最新开发版」。
- **发布流程补一条硬规则**：`docs/VERSIONING.md` 增加「每次发版必须同步的对外材料」——`README.md`、`README.en.md`、`docs/INDEX.md` 三项，并要求发版后实际打开线上站点核对，不能只看构建成功。

## [0.13.3] - 2026-12-09

### Changed
- 文档站首页重写、安装命令统一为 pip install onetruth

## [0.13.2] - 2026-12-09

### Added
- **onetruth 正式上线 PyPI**：`pip install onetruth` 可用，无需再从 git 安装。
  - PyPI 项目：<https://pypi.org/project/onetruth/>
  - 已配置 **Trusted Publishing**（GitHub OIDC），推 `v*` tag 自动发布，仓库不保存长期 token。

### Changed
- README / README.en.md / DEPLOYMENT.md 的首选安装方式改为 `pip install onetruth`，git 安装降为「最新开发版」。
- README 增加 PyPI 版本徽章。
- `scripts/bump.py` 现在同时同步中英文 README 的版本徽章，避免英文页徽章落后。

## [0.13.2] - 2026-12-09

### Changed
- PyPI 发布上线，安装方式改为 pip install onetruth

## [0.13.1] - 2026-12-09

### Added
- **PyPI 发布流程**：`release.yml` 新增 `publish-pypi` job，用 Trusted Publishing（OIDC）发布，仓库里不保存任何长期凭据。
  - 由仓库变量 `PYPI_TRUSTED_PUBLISHER=enabled` 控制；未配置时该 job 跳过（skipped 不算失败），不会让每次发版变红。
  - 已存在的版本用 `skip-existing` 跳过，重推 tag 不报错。
- `docs/VERSIONING.md` 增加 PyPI 发布两种方式的完整步骤，并写明有效 token 的格式特征（`pypi-` 前缀、100+ 字符）。

### Verified
- 构建产物在干净 venv 中安装通过：`ott --version` → `0.13.0`，`ott eval` → 8/8。
- `twine check` 对 wheel 与 sdist 均 PASSED。
- `onetruth` 包名在 PyPI 可用（查询返回 404）。

## [0.13.1] - 2026-12-09

### Changed
- PyPI Trusted Publishing 发布流程

## [0.13.0] - 2026-12-09

### Changed
- CI 模板 + 英文 README + 真实 Postgres 验证

## [0.13.0] - 2026-12-09

### Added
- **CI 集成模板**：`ci-templates/github-actions.yml` 与 `ci-templates/gitlab-ci.yml`，复制即用；`docs/CI_TEMPLATES.md` 说明退出码语义、证据上传与跨运行对比的缓存前提。
- **英文 README**：`README.en.md`，与中文版同结构，顶部语言互链。
- **真实 Postgres 验证**：
  - `tests/test_postgres_integration.py`（6 项，默认跳过，设置 `ONETRUTH_TEST_PG_DSN` 启用）。
  - CI 新增 `postgres` job，用 `postgres:16` service 容器跑同一组测试。
  - 新增可选依赖 `onetruth[postgres]`。

### Fixed
- **Postgres 存储的 upsert 只更新 `summary`**：`ON CONFLICT (run_id) DO UPDATE` 漏了 `kind` / `finished_at` / `total` / `counts` / `pass_rate`，导致重复上报同一 `run_id` 时列表页显示的仍是第一次的统计值。文件存储下每次整份覆盖，所以这个 bug 只有连真实 Postgres 才会暴露。

### Verified
- 本机 WSL 内 PostgreSQL 17.12 + psycopg 3.3.10：建表、上报、列表、详情、HTML 页、重复上报更新全部通过。
- 全量测试 288 项（含 6 项真实 Postgres 集成）。

## [0.12.2] - 2026-12-09

### Changed
- 修复能力矩阵误报 adb 未安装

## [0.12.2] - 2026-12-09

### Fixed
- **能力矩阵误报**：`ott caps` 曾用 `shutil.which("adb")` 判断 adb，绕过了新的 `ONETRUTH_ADB_PATH`；当 Appium 已装、只是 Server 未启动时，会把真实原因改写成「adb 未安装」，误导排查方向。
  现在直接采用 `capability()` 的真实原因链（Appium 二进制 → Server → adb → driver → 设备），不再二次改写。
- 新增回归测试锁定该行为。

## [0.12.1] - 2026-12-09

### Changed
- APP 用例静态校验 + ONETRUTH_ADB_PATH

## [0.12.1] - 2026-12-09

### Added
- **`ott app <cases>`：APP 用例静态校验**。不启动模拟器、不连接 Appium，即可检查：
  - Android `package` + `activity` / iOS `bundle_id` 是否齐备（占位符会被判为未配置）
  - 动作是否受支持、`expect_text` / `expect_value` 是否带 `value`
  - 写操作是否有 `readback` 声明，且最后一次写之后有回读断言
  - 写操作是否误用坐标定位
  末尾只读探测环境就绪度（adb 路径 / Appium CLI / Appium Server），不启动任何程序。
- **`ONETRUTH_ADB_PATH`**：模拟器自带的 adb 通常不在 PATH，可用该变量直接指向具体 `adb.exe`，无需改全局 PATH。
- 测试 16 条（静态校验 13 条 + adb 路径解析 3 条），全量 281 条。

### Changed
- `ott doctor` 的 adb 缺失提示补充 `ONETRUTH_ADB_PATH` 用法。

## [0.12.0] - 2026-12-07

### Changed
- UI 截图证据 + 原生 APP（Appium）

## [0.12.0] - 2026-12-07

### Added
- **原生 Android / iOS APP 测试（Appium）**：`app-android` / `app-ios` 进入统一用例 `TARGETS`，支持 Appium WebDriver 协议（session、定位、点击/输入、文本/可见性/输入值断言、截图、页面层级取证）。
  - `click / tap / fill` 默认视为写操作，必须提供 `readback` 声明和写入后的 `expect_text / expect_visible / expect_value` 回读断言；仅坐标的写操作直接 `BLOCKED`。
  - 安装本地 APK/IPA 需在用例中显式 `allow_install: true`；默认 `noReset=true`，不卸载、不清 App 数据。
  - Android 支持 adb logcat 取证（限诊断行、脱敏凭证字段）；iOS 需 macOS + Xcode + XCUITest Simulator，缺前置记 `NOT_RUN`。
  - 能力矩阵新增 `app-android` / `app-ios` 两端，缺工具/设备时如实报告原因与安装指引。
- **Web / H5 UI 证据增强**：每条用例保存截图证据（含 SHA256），控制台错误、页面异常、网络失败（请求失败 + HTTP 4xx/5xx）作为结构化证据；Playwright Trace 默认关闭，`--capture-trace` 或用例 `capture_trace` 显式开启。
- **报告证据链接**：失败明细中截图等证据渲染为相对报告目录的可点击链接，跨目录路径回退为原文显示，不会误生成死链。
- `ott run-unified` 新增 `--appium-url`、`--udid`、`--capture-trace`；`ONETRUTH_APPIUM_URL` / `ONETRUTH_APPIUM_UDID` 环境变量可用。
- `examples/unified-app-demo.json`、`docs/APP_TESTING.md`。
- 测试：59 项专项（Appium 协议模拟、Web/H5 真实浏览器截图与 Trace、隐藏元素断言、报告链接、设备缺失门禁），全量 265 项。

### Fixed
- Web `expect_visible` 原用 `element.count()` 判断，隐藏但存在于 DOM 的元素会误判 PASS；改为 `is_visible()`。
- Web `expect_text` 缺 `value` 时按空断言放行；现要求显式 value，缺失记 `BLOCKED`。
- Appium 写操作回读门禁：`click/tap/fill` 只在 `case.write=true` 时才检查回读，导致带 `write: true` 的用例把所有步骤都当成写步骤；现按动作类型判定。

### Verified
- 本机 Chromium：Web/H5 截图 + SHA256 证据、Trace 显式开启、隐藏元素 `expect_visible` 判 FAIL，均实测。
- Appium 协议模拟服务：session 创建/销毁、定位降级链、文本断言、写操作回读门禁、无设备时 `NOT_RUN`、iOS 非 macOS 平台门禁，均通过。
- 本机无 adb / Appium / iOS 环境：`app-android` / `app-ios` 能力矩阵如实显示不可用及原因；**真机验收需接入 Android 模拟器/真机与 macOS 测试节点，尚未完成**。

## [0.11.1] - 2026-12-07

### Fixed
- **README 过期内容**：
  - 「九个版本的对外说明」→ **十六个**（实际发布数）。
  - 路线图仍写着「小程序执行桥接（miniprogram-automator）」「axe-core 全量规则」为待办——两者在 v0.8 / v0.10 已完成，改为真实待办（Postgres 验证 / 证据级对比 / 陌生项目试跑）。
  - 能力地图漏了「跨端串联」「团队协作」，可访问性仍写「仅静态」；已补齐。
  - 架构图执行层缺小程序/性能，输出层缺对比与团队站。

### Added
- README 新增「跑完之后」一节：`ott diff` 与 `ott serve` 的实际用法与输出。
- **`ott eval` 新增 `vcount` 检查**：README 里「N 个版本的对外说明」必须与 `RELEASE_NOTES.md` 的版本表行数一致，防止这个数字再次悄悄过期。
- 测试：中文数字解析（十六/十/二十）与版本数一致性。

### Changed
- 命令分组重排：`compile` / `run-unified` / `chain` 归入「生成与执行」，`diff` / `serve` 归入「判定与报告」；此前它们被堆在「安全与质量」下，属于归类错误。

## [0.11.0] - 2026-12-07

### Added
- **并发执行**（`ott run --workers N`）：读用例线程池并行、写用例严格串行且排在读之后；结果按原始用例顺序归位；单用例异常收敛为 `BLOCKED`，不拖垮整轮。
- **运行对比**（`ott diff`）：按 `(case_id, target)` 配对，输出六类结果——回归 / 修复 / 仍未通过 / 状态变化 / 新增 / 消失。
  - `--strict` 有回归即非零退出，可作 CI 门禁。
  - 默认对比最近两次运行，`--base` / `--head` 可指定任意两次。
- `docs/RUNS.md`：并发语义、对比语义与典型工作流。
- 测试 14 条（并发结果一致性与顺序、写操作串行、diff 六类判定、用例身份含端）。

### Changed
- 「仍失败」分类更名为「仍未通过（FAIL / BLOCKED）」：`BLOCKED` 是「没能判定」，不是「坏代码」。
- 报告底部固定提醒「消失的用例不等于修好了」。

## [0.10.0] - 2026-12-07

### Added
- **跨端串联**（`chain.py` / `ott chain`）：上一步的结果用 `save` 捕获、`{{var}}` 注入下一步，实现「API 创建 → 页面按同一 id 打开」这类链路。
  - 最小 JSONPath（`$.a.b` / `$.items[0].id`），路径不存在判 FAIL 而非空值。
  - 首个非 PASS 步骤即停止，后续不再执行（依赖已断）。
  - 校验前向引用：引用未捕获的变量直接拒绝整个链路。
- **浏览器级可访问性**（`ott a11y --url`）：真实渲染下检查对比度（WCAG 相对亮度）、正数 `tabindex`、`aria-hidden` 内可聚焦元素；可选加载 axe-core（`ONETRUTH_AXE_PATH`，不联网下载）。
- **团队报告服务**（`ott serve`）：只读/上报双令牌、HTML 报告站、`/api/runs` 接口、审计日志、8 MB 上传上限、默认仅回环、可显式 `--allow-remote`。
- Postgres 存储适配器（需 `psycopg`）；缺驱动时明确说明并回退文件存储。
- `examples/chain-demo.json`、`docs/CHAINS.md`、`docs/TEAM_SERVER.md`；`docs/ACCESSIBILITY.md` 增补浏览器模式。
- 测试 33 条（链式插值/捕获/停止、浏览器审计、团队服务权限与审计、存储回退）。

### Fixed
- 链式校验曾把上下文变量（`base_url` / `web_base`）当成未定义而拒绝执行；现支持已知变量集合。
- 示例页面新增 `/tasks/<id>` 详情路由与 `/a11y` 路由，用于跨端链路与可访问性实测。

### Verified
- `ott chain examples/chain-demo.json --demo`：API 创建任务 `task_id=3` → API 回读 → 页面 `/tasks/3` 断言 id 出现，三步全 PASS。
- `ott a11y --url …/a11y`：内置规则命中对比度 1.54:1 与 aria-hidden 可聚焦；加载 axe-core 4.10.2 后共 13 项（8 项来自 axe）。
- `ott serve` 实测：匿名 401、viewer 可读不可写、reporter 可上报、审计日志逐条记录。

## [0.9.0] - 2026-12-07

### Added
- **统一用例模型**（`unified.py`）：一条用例声明 `targets` + `bindings.<target>`，编译成各端原生格式。
  - 校验：缺 id / 重复 id / 未知端 / 空 bindings / 目标端无 steps 一律报错。
  - 缺口语义：**没声明的端不算缺口**；**显式要求但没绑定的端**判 `NOT_RUN` 并写明原因，绝不静默跳过。
- **跨端执行**（`unified_runner.py`）：调度 api / web / h5 / db / mp-wechat / perf 六类适配器，合并成同一份 `summary.json` 与报告。
- **报告新增「端」列**：同一用例在不同端的结论并排展示。
- `ott compile <file> [--targets] [--json] [--out]`：只看编译计划。
- `ott run-unified <file> [--demo] [--targets] [--base-url] [--project] [--dsn]`：执行并出合并报告。
- `examples/unified-demo.json`：4 条用例覆盖 5 个端，7 个投影。
- `docs/UNIFIED_CASES.md`。
- 单元测试 21 条（加载校验、六端投影、缺口语义、跨端合并）。

### Fixed
- 报告渲染遇到无 `path` 字段的证据（Web/性能/小程序）会 `KeyError` 崩溃；改为按证据类型分别展示（path / metrics / tool / detail）。
- 统一执行曾在 demo 模式下让 Web/H5 跑在 API 服务上，导致假失败；现按端分别启动 API 示例与页面示例服务。
- 编译计划的统计文案曾写成「4 条用例 × 5 个端」，实际是「4 条用例覆盖 5 个端、共 7 个投影」。

### Verified
- `ott run-unified examples/unified-demo.json --demo`：PASS=6、FAIL=1（预埋的 API 缺陷），通过率 85.7%，7 个投影覆盖 api/web/h5/db/perf。
- 同一条「已归档任务不允许编辑」在 api 判 FAIL、在 web/h5 判 PASS，跨端差异在同一份报告可见。

## [0.8.0] - 2026-12-07

### Added
- **微信小程序执行桥接（官方 wechatide Skills）**
  - 自动发现并解析 `wechatide-tools/references/tools.yaml`（实测为 JSON），共 53 个工具。
  - **工具名与参数强校验**：不在注册表中的工具直接拒绝；缺必填、多传未知参数都报错。
  - 建模真实交互：需要人操作的动作返回 `status=pending` + `taskId`，判为 `BLOCKED` 并提示去授权；`ONETRUTH_MP_POLL_SECONDS` 可自动轮询。
  - 兼容两种信封：成功 `{ok:true,result:{...}}` 与失败 `{ok:false,message}`。
  - 图片证据按**文件头**校正扩展名（工具实际返回 JPEG，即使路径写 `.png`）。
- **性能测试（k6）**
  - `build_script` 把声明式场景编译成 k6 脚本；`evaluate` 解析 `--summary-export`。
  - 兼容 k6 v2 扁平结构与旧版嵌套 `values`；**优先采信 k6 自己的 thresholds 判定**（`true` = 击穿，对应退出码 99）。
  - 缺 k6 时全部 `NOT_RUN` 并给出三平台安装命令，绝不伪造通过。
  - `ott perf --demo`、`ott perf --base-url ... --cases perf.json`。
- `docs/MINIPROGRAM.md`、`docs/PERFORMANCE.md`。
- 单元测试 28 条（工具注册表校验、信封解析、pending 语义、图片嗅探、k6 脚本生成与阈值判定）。

### Fixed
- 小程序前置检查在 skill 缺失时仍报「前置齐备」——现要求 `wechatide` + skill + 登录态三者齐备。
- `ott perf --json` 混有人类可读前缀；改为纯 JSON。
- 示例 HTTP 服务在压测收尾时刷 `ConnectionResetError` 堆栈；改为静默处理（客户端断连不是错误）。

### Verified
- 在本机对真实小程序项目（appid `wxd893e5f180c69b75`）验证：`check_wechatide_status` 成功、`open_project_window` 返回 `winId=s1`、`simulator_screenshot` 输出 319×691 真实画面。
- 本机安装 k6 v2.4.0：`ott perf --demo` 判 `PASS`；把阈值改为 `p(95)<0.0001` 后判 `FAIL`（击穿）。

## [0.7.1] - 2026-12-07

### Added
- README 顶部增加 **docs · online** 徽章，直接指向在线文档站。
- 仓库 About 已配置：Description、Website（GitHub Pages）、12 个 Topics。

### Changed
- 文档站正式上线：<https://tianya066.github.io/onetruth/>（GitHub Pages，推送 `docs/` 自动部署）。

## [0.7.0] - 2026-12-07

### Added
- **`ott site`**：零依赖静态文档站生成器。自带 Markdown 子集渲染（标题 / 段落 / 列表 / 表格 / 代码块 / 引用 / 行内格式 / 图片），不需要 Node、Vite、Jekyll 或任何第三方包。
- **12 页文档站**：首页、版本说明、安装部署、产品定义、架构决策、数据模型、多端适配、安全测试、数据库断言、可访问性、AI 能力、版本与发布。
- **站点能力**：侧边分组导航、页内目录（自动置于 H1 之后）、客户端搜索、深浅色自适应、移动端适配（表格横向滚动而非硬折行）。
- **`docs/INDEX.md`**：面向公众的文档站首页（不直接暴露内部文案稿）。
- **GitHub Pages 自动部署**（`.github/workflows/pages.yml`）：推送 `docs/` 即构建并发布。
- **视觉验收脚本** `scripts/preview_site.py`：用 Chromium 对 6 个页面 × 桌面/移动两种视口截图，并检查页面非空白。
- **测试 13 条**：Markdown 渲染（表格对齐、代码转义、图片先于链接、HTML 注入防护）、构建产物（页数、资源拷贝、站内链接可解析）。

### Changed
- `scripts/bump.py` 额外同步 `docs/RELEASE_NOTES.md` 的「当前最新」版本号。
- README 文档索引补充在线文档站与生成命令。
- RELEASE_NOTES 增加 v0.6.3 与 v0.7.0 两行，补上 v0.7 主题小节。

### Fixed
- 站点首页原先把内部文案稿（`HOMEPAGE.md`）当首页发布，标题是「官网首页文案」；改为独立的 `INDEX.md`。
- 图片 Markdown 原先不渲染，架构图在站内显示为文字；现支持 `![alt](src)` 并随构建拷贝 `docs/assets/`。
- 移动端长 URL 撑破表格、单词被从中间拆断；改为表格容器横向滚动 + 代码不换行。

## [0.6.3] - 2026-12-07

### Added
- **`docs/RELEASE_NOTES.md`**：把 0.1.0 → 0.6.2 九个版本整理成面向使用者的发布说明，含主题、能力、三次补丁的教训与版本节奏表。
- **`docs/HOMEPAGE.md`**：官网 / 落地页文案母本（Hero、痛点对照、能力地图、三条红线、架构、FAQ、适用与不适用）。
- **`docs/assets/logo.svg`**：单色印章式 Logo（一个圆、一个勾、一条线）。
- **`docs/assets/architecture.svg`**：四层架构图（输入 → 摄取生成 → 执行 → 七态判定）。
- **文档链接检查**：`ott eval` 新增 `links` 项，README 与 `docs/*.md` 里的相对链接必须指向真实文件。
- **版本徽章自动同步**：`scripts/bump.py` 升级版本时同步更新 README 徽章，避免徽章过期。

### Changed
- **README 全面重构**：从「开发日志式」改为「产品式」——顶部居中 Logo + 标语 + 徽章，先讲为什么，再讲 60 秒上手，命令按接入/生成执行/判定报告/安全质量/AI/治理六组归类，并补齐能力地图、架构图、文档索引。
- README 修正过期的路线图描述（Web/H5 已完成，不再写「下一步」）。
- README 的「参与」小节增加两条硬约定：禁止把 BLOCKED/NOT_RUN 变成 PASS；新增运行时资产必须进 package-data 并补测试。

## [0.6.2] - 2026-12-07

### Fixed
- **评测集未打包**：`evals/` 只在仓库里，安装版 `ott skillopt` 报「找不到评测集」。
  现随包发布 `onetruth/evals/*/*.jsonl`，并加回归测试锁住。

> 这是本类问题的第二次（前一次是 `prompts/registry.json`）：**凡是运行时读取的资产，必须进 package-data 并有用例守住。**

## [0.6.1] - 2026-12-07

### Fixed
- **CI 顺序**：`ott predict` / `ott regress` 等依赖项目状态的检查在 `ott init demo` 之前执行，导致 CI 红。
  现统一为「先 init + run，再跑依赖历史的检查」。
- **CLI 降级**：`ott predict` / `ott regress` 在非项目目录下曾抛 `SystemExit`；现返回可读提示与退出码 2。

## [0.6.0] - 2026-12-07

### Added
- **缺陷预测**（`ott predict`）：基于历史运行的失败率、不稳度、写操作、阻塞、最近失败计算风险分，每条附依据；离线可用，模型只能解释排名。
- **日志智能分析**（`ott logs`）：时间戳/UUID/IP/十六进制/数字归一化为模板，按模板聚类，检测新模板、放大（≥3 倍且 ≥5 次）、错误级日志与单模板垄断。
- **测试数据构造**（`ott data`）：确定性可复现（seed），正常行 + 每个字段独立的边界行（空串/最大长度/Unicode/纯空格/SQL 形状/XSS 形状）；邮箱使用 example.com 保留域，手机号使用 1380000xxxx 测试段。
- **结构化评审**（`ott review`）：需求（不可测表述/缺异常/缺边界/缺待确认）、测试计划（缺回滚/数据/环境/完成标准）、代码 diff（eval/exec/裸 except/可变默认参数/shell=True/TLS/硬编码凭据/TODO）。
- **AI 评审增强**（`ott review --ai`）：模型发现必须带原文引用，标 `source=ai` + `needs_review`；无引用直接丢弃；不能删除规则发现；严重度非法收敛为 medium；上限 10 条。
- **智能回归推荐**（`ott regress`）：直接相关 + P0 冒烟 + 历史高风险（≥40 分）三信号，明确列出未选用例与原因。
- **SkillOpt**（`ott skillopt`）：复刻「轨迹驱动编辑 + 验证门控」，仅当验证分严格提升才采纳，且候选不得删除「禁止」类硬规则；产物写 `best_skill.md`。
- 新增提示词 `casegen`、`review` 并登记到 `prompts/registry.json`。
- `evals/` 评测集：agent_plan / triage / casegen（rubric + behavior 两类用例）。
- `docs/AI_CAPABILITIES.md`：四类 AI 应用、评审护栏、Agent 与回归、前沿跟踪与边界。
- 测试 45 条（预测 6、日志 7、数据 7、评审 7、回归 4、SkillOpt 5、AI 评审增强 7、其余）。

### Fixed
- 评审发现 ID 曾由标题截断生成（出现 `CODE-shell=` 这类乱码），改为显式规则 ID。
- 回归推荐曾把「风险分 > 0」当成高风险，导致几乎全选用例，退回「全量跑」；改为 ≥40 分。
- SkillOpt 候选最小长度从 40 字符放宽到 20，避免误拒中文提示词。

## [0.5.0] - 2026-12-07

### Added
- **H5 适配器**：iPhone / Android / Tablet 三套设备档案（视口、DPR、触摸、移动 UA），复用 Web 的定位链与步骤执行。
- `ott h5 --demo --device iphone|android|tablet`：移动视口下跑同一批定位用例。
- **数据库只读断言**（`ott db`）：`SELECT / WITH / PRAGMA / EXPLAIN` 白名单 + 写关键字扫描 + SQLite `mode=ro` 三层保证；支持 `row_count` / `min_rows` / `max_rows` / `values` / `unique` 断言。
- **可访问性静态检查**（`ott a11y`）：6 条规则（lang、img alt、表单标签、按钮文本、标题层级、div 假按钮），支持 `--json` 与 `--strict` CI 门禁。
- **小程序前置探测**（`ott mp`）：真实检测 9420 端口与 `miniprogram-automator`，不可用时 `BLOCKED` 并给逐条清单。
- `docs/DB_ASSERTIONS.md`、`docs/ACCESSIBILITY.md`。
- 内置示例库（2 个真实缺陷 + 1 条只读门禁用例）与可访问性反面示例页。
- 测试 26 条（只读门禁 8 条、示例库 5 条、可访问性 5 条、H5 3 条、小程序 2 条、能力矩阵 2 条、DSN 1 条）。

### Fixed
- **SQLite DSN 解析**：`sqlite:///./a.db` 曾被当成绝对路径 `/a.db`，导致「数据库文件不存在」的假错误。现按 SQLAlchemy 语义区分三斜杠（相对）与四斜杠（绝对）。
- `--json` 输出改为纯 JSON（原先混有人类可读前缀，CI 解析脆弱）。

## [0.4.0] - 2026-12-07

### Added
- **Locator 降级链**：`testid → role+name → text → css → visual → coordinate`，逐级降级且**必须留痕**（`skipped` 写进结果）。
- **写操作封顶**：写用例只剩坐标可用时直接 `BLOCKED`，不允许降级到像素点击。
- **离线 DOM**（`adapters/dom.py`）：不依赖浏览器即可验证整条链；文本匹配优先最内层元素，避免命中聚合祖先。
- `ott locator --demo [--json]`：用内置示例页验证 7 个定位场景（含「写操作拒绝坐标」）。
- `ott caps [--json]`：目标端能力矩阵（api / web / db / perf / mp-wechat），不可用项必须给原因。
- `ott web --demo`：Web 适配器走真实 Playwright；缺浏览器时全部 `NOT_RUN` 并给出安装命令。
- `WebAdapter`（`adapters/web.py`）与 `adapters/base.py`（能力矩阵 + 渲染）。
- 内置中性示例页（一个按钮有 testid、一个只有文本、一个只有坐标），用于演示降级链。
- `docs/MULTI_TARGET.md`：定位链规则、写操作封顶理由、离线验证与真实浏览器分工、新增端的步骤。
- 测试 13 条（定位链顺序、降级留痕、最内层匹配、XPath 不支持、能力矩阵、缺浏览器 NOT_RUN）。

### Fixed
- **能力矩阵误报**：原先只检查 `playwright` 包是否可导入，浏览器未下载仍显示「可用」，随后启动直接崩溃。
  现检查浏览器目录，并在启动失败时返回 `NOT_RUN` 而不是抛异常。

## [0.3.1] - 2026-12-07

### Fixed
- **打包遗漏**：`prompts/registry.json` 未被 package-data 收录，导致安装版 `ott eval` 报「registry 为空」。现同时打包 `prompts/*.md` 与 `prompts/*.json`。
- **安装版自检误报**：`ott eval` 原把「仓库级文档/skill 检查」当失败；现已识别安装模式并明确标注「跳过」，不再把不适用说成不合规。

### Added
- 回归测试：断言 `prompts/registry.json` 随包发布（防止再次漏打）。

## [0.3.0] - 2026-12-07

### Added
- `ott doctor --json`：机器可读体检，供 CI 与脚本消费。
- 体检项按**当前平台**给出安装命令（winget / brew / apt），并说明缺该工具会影响哪些端。
- `ott status [--json]`：一屏看来源数、需求点、用例、最近运行七态、最近安全扫描、追溯链状态。
- `ott eval`：自检文档齐全性、提示词结构、用例不变式、skill 结构、提示词判定禁令、项目状态。
- MCP **resources**：`ott://status`、`ott://report/latest`、`ott://security/latest`。
- MCP **prompts**：`ott_smoke`、`ott_casegen_review`、`ott_triage_failure`；工具调用增加 `structuredContent`。
- 部署资产：`Dockerfile`（多阶段、非 root）、`docker-compose.yml`（含 scan profile）、`Makefile`、
  `.devcontainer`、`scripts/install.sh`、`scripts/install.ps1`。
- `docs/DEPLOYMENT.md`：三条安装路径、缺工具对照表、Docker / CI 用法、常见问题。
- 测试：新增 12 条（体检 JSON、安装命令、自检、状态、MCP 表面），合计 39 条。

### Changed
- `prompts/agent_plan.md` 增加显式禁令（禁止声称判定结论、禁止编造需求、禁止跳过门禁、同动作最多两次）。
- 提示词纳入 `prompts/registry.json` 版本登记，`ott eval` 会校验「有版本 / output=json / 含硬规则」。
- CI 增加自检、doctor JSON、status、MCP 表面断言，以及独立的 Docker 构建与容器内运行任务。

## [0.2.0] - 2026-12-07

### Added
- **安全测试 `ott secure`**：13 项非破坏性检查（响应头、指纹、CORS、未鉴权、无效令牌、IDOR、错误泄露、Cookie、危险方法、反射 XSS、报错 SQLi、限流）。
- **授权范围门禁**：`authorized` / `targets` 白名单 / `expires` / prod 拒绝主动探测；缺 scope 直接拒绝执行（退出码 4）。
- **误报控制**：`SEC-AUTH-01` 先用随机路径做 catch-all 基线；IDOR 固定为 `OBSERVATION`，需人工确认对象级授权。
- **MCP 工具 `ott_secure`** 与 **agent 动作 `secure`**，与 CLI 同受 scope 门禁约束。
- 内置不安全示例服务（`ott secure --demo`），用于演示检查项而不影响真实目标。
- `docs/SECURITY_TESTING.md`：授权模型、检查项、结果读法与不覆盖范围。
- 安全测试用例 13 条（scope 拒绝、检查命中、误报控制、报告生成）。

### Changed
- 帮助与 README 增加安全章节；`ott secure --fail-on critical|high` 供 CI 使用。

## [0.1.0] - 2026-12-07

### Added
- 七态判定：`PASS / FAIL / BLOCKED / NOT_RUN / OBSERVATION / NON_DEFECT / KNOWN_GAP`。
- 通过率口径：分母只含 `PASS + FAIL + OBSERVATION`；全域跳过显示 `N/A`。
- `ott doctor`：环境体检，输出「可用 / 降级可用 / 阻断」三段，每项说明影响哪些端。
- `ott ingest`：摄取 md / txt / docx / OpenAPI，产出带 `anchor` 的需求点。
- `ott casegen`：规则式用例草稿（无需模型）+ 待确认项，评审后入库。
- `ott run`：HTTP 执行，每一步落证据，按七态归类。
- `ott report`：从台账渲染 Markdown 报告，数字可逐条回算。
- `ott trace`：断链检查，三类孤儿（无用例来源 / 无证据 PASS / 写操作无 readback）报错退出。
- `ott do`：测试 agent，AI 选动作、台账定真值；无模型时走规则回路；全过程写 journal。
- MCP server（stdio）：8 个工具，任何 AI 客户端可接入。
- 4 个可复用 skill：onboard / casegen / triage / release-advice。
- 14 条不变式测试。
