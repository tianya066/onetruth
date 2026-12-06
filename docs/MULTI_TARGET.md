# 多端适配

## 原则

一套用例模型，多端执行，同一份七态台账。端只是插头，判定口径不变。

| 原则 | 含义 |
|---|---|
| 能力矩阵诚实 | 「包已安装」不等于「能用」。浏览器没下载就显示不可用 |
| 缺失即 NOT_RUN | 不等同失败，也不伪造通过与耗时 |
| 定位可降级但必须留痕 | 命中哪一级、跳过了哪一级，都写进证据 |
| 写操作不降级到坐标 | 点错按钮不可逆，宁可 BLOCKED |

## 能力矩阵

```bash
ott caps          # 人读
ott caps --json   # 机器读
```

| 端 | v0.4 状态 | 说明 |
|---|---|---|
| `api` | ✅ 可用 | 标准库实现，无第三方依赖 |
| `web` | 取决于环境 | 需要 Playwright **包 + 浏览器**，缺一即 `NOT_RUN` |
| `db` | 计划 v0.5 | 只读断言 |
| `perf` | 计划 v0.5 | k6 |
| `mp-wechat` | 计划 v0.5 | 开发者工具 9420 |

## Locator 降级链

```
testid → role+name → text → css → visual → coordinate
```

| 级别 | 适用 | 说明 |
|---|---|---|
| `testid` | 首选 | `data-testid`，最稳定，改版不易断 |
| `role` | 次选 | 可访问性角色 + 名称（button / textbox / link…） |
| `text` | 降级 | 文案匹配；会优先选最内层元素，避免命中聚合祖先 |
| `css` | 降级 | `#id` / `.class` / `tag` / `[attr=value]`；**不支持 XPath** |
| `visual` | 有风险 | 图像/文字特征（真实浏览器用图像匹配，离线用 alt/aria-label 近似） |
| `coordinate` | 只读 | 像素坐标；**写操作禁止降到这一级** |

### 两条硬规则

1. **降级必须留痕**：`Resolution.skipped` 记录跳过了哪些级别，报告里能看到「用了哪一级、为什么」。
   self-healing 不许静默替换。
2. **写操作封顶在 `visual`**：如果只剩坐标可用，直接 `BLOCKED` 并提示「补 data-testid 或可访问性名称」。
   理由很直白：点错按钮的代价不可逆，而读操作点错最多是多一次请求。

## 离线验证（不需要浏览器）

```bash
ott locator --demo
```

用内置示例页验证整条链：有 testid 的走 testid，没有的降级到 text，写操作只有坐标时被拒绝。

```
| 用例 | 命中级别 | 降级 | 跳过 | 预期 | 结果 |
| LOC-TEXT-02 | text | 是 | testid | text | OK |
| LOC-WRITE-COORD-06 | — | 否 | — | blocked | OK |
```

这一步的意义：**先用纯逻辑证明规则对，再让浏览器去证明页面能跑**。两者分开，缺浏览器时规则仍然可测。

## 真实浏览器执行

```bash
python -m playwright install chromium     # 只装包不够，还要下载浏览器
ott web --demo
```

缺浏览器时的输出：

```
Web 适配器不可用：Playwright 包已安装，但浏览器未下载（playwright install chromium）
这些用例将记为 NOT_RUN（不是失败）。
```

## 新增一个端

1. 在 `src/onetruth/adapters/<name>.py` 定义 `target` 与 `available() -> (bool, reason)`。
2. 在 `adapters/base.py` 的 `capabilities()` 注册，缺工具时给出安装命令。
3. 执行入口接受 `(cases, base_url)`，返回带 `verdict` / `reason` / `evidence` 的结果。
4. 缺前置**必须**返回 `NOT_RUN` 或 `BLOCKED` 并写明原因，不许静默跳过。
5. 补两条测试：正常路径 + 缺前置时阻塞。

## 本版不覆盖

- 小程序、Android、桌面端（v0.5）。
- 视觉匹配的真实实现（当前 `visual` 在离线 DOM 里是 alt/aria-label 近似）。
- 录制回放与 codegen。
