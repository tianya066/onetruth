# AI 测试能力

本页对应「AI 驱动测试效能提升」的四类诉求，逐条说明 OTT 怎么落地、边界在哪。

## 一、AI 在测试领域的四个应用

| 能力 | 命令 | 需要模型 | 产出 |
|---|---|---|---|
| 用例智能生成 | `ott casegen` / `ott_do` | 可选 | 可追溯用例草稿 + 待确认项 |
| 缺陷预测 | `ott predict` | **不需要** | 可解释风险分（每条带依据） |
| 日志智能分析 | `ott logs <file>` | 不需要 | 模板聚类 + 新模板/放大/错误检测 |
| 测试数据构造 | `ott data` | 不需要 | 确定性、可复现的合成数据 |

### 缺陷预测为什么不需要模型

分数来自**真实发生过的历史**：失败率、结果不稳定度、是否写操作、是否阻塞、最近是否失败。
每个分数都带依据（例如「3 次运行中失败 2 次；写操作用例」）。

模型只能**解释**排名，不能改数字。理由很简单：一个无法审计的预测，团队不会信，也不敢用它砍测试范围。

### 日志分析怎么判异常

1. 把时间戳、UUID、IP、十六进制、数字替换成占位符 → 得到模板；
2. 按模板聚合计数；
3. 三类异常：**新模板**（基线里没有）、**放大**（≥3 倍且 ≥5 次）、**错误级日志**；
4. 外加「单模板占比 ≥50%」提示可能掩盖其他信息。

## 二、LLM 辅助评审

```bash
ott review requirement.md          # 需求评审（规则）
ott review plan.md --kind plan     # 测试方案评审
ott review fix.diff --kind code    # 代码 diff 评审
ott review requirement.md --ai     # 追加模型发现（标注待确认）
```

### 规则评审（不需要模型）

| 类型 | 检查 |
|---|---|
| 需求 | 不可测表述（尽快/友好/适当）、缺异常路径、缺边界、缺待确认项 |
| 测试计划 | 缺回滚、缺数据来源、缺环境说明、缺完成标准 |
| 代码 diff | eval/exec、裸 except、吞异常、可变默认参数、`shell=True`、关闭 TLS、硬编码凭据、TODO |

### AI 评审的护栏

- AI 发现必须带 **原文引用**（`quote`）；没有引用的直接丢弃，无法核对；
- 每条标 `source: ai` + `needs_review: true`，在报告里显示「待人工确认」；
- AI **不能删除或降级**规则发现；
- 严重度非法值一律收敛为 `medium`；
- 最多 10 条，避免刷屏。

## 三、AI Agent 与智能回归

### 自然语言驱动

```bash
ott do "跑一次冒烟并告诉我结论" --demo
```

agent 只选动作（ingest / casegen / run / triage / report / secure / finish），**判定由台账产生**。
无模型时走规则回路，同一套流程仍然可跑。

### 智能回归范围

```bash
ott regress --changed src/order/cancel.py src/user/profile.py
```

三个信号：直接相关（文件名/模块名命中用例的 source/anchor/title）、P0 冒烟必跑、历史高风险（≥40 分）。

输出会**明确列出未选用例与原因**。这一点很重要：回归推荐最容易变成「全选」或「漏选」，
两者都会让人不再相信它。

## 四、前沿跟踪

| 项目 | 是什么 | 我们怎么用 |
|---|---|---|
| [microsoft/SkillOpt](https://github.com/microsoft/SkillOpt) | 文本空间的 skill 优化器：轨迹驱动编辑 + 验证门控 + `best_skill.md` | `ott skillopt` 复刻这套门控：**验证分不提升就拒绝** |
| [droidrun/mobilerun](https://github.com/droidrun/mobilerun) | LLM 无关的移动端 agent | 作为小程序/APP 端的执行桥接候选（v0.7） |
| AI Code Review | diff → 结构化发现 | 已实现为 `ott review --kind code`，发现进同一份报告 |

### ott skillopt 怎么工作

```bash
ott skillopt triage                # 只评估
ott skillopt triage --apply        # 通过门禁后写 best_skill.md
```

1. 读 `evals/<name>/golden.jsonl` 评测集；
2. rubric 用例检查提示词本身（必须包含/禁止包含）；
3. behavior 用例需要模型，**没有模型就跳过，不计入分母**（不假装通过）；
4. 有失败项才请模型提候选；
5. **只有分数严格提升**才采纳；
6. 额外护栏：候选删除「禁止」类硬规则 → 直接拒绝。

这就是 SkillOpt 最值得抄的一点：**编辑本身也要被测试**。

## 五、边界（写清楚才能被信任）

| 不做 | 原因 |
|---|---|
| 让 AI 判 PASS/FAIL | 模型会用措辞伪造通过 |
| 用 AI 改测试结果或报告数字 | 数字只能来自台账 |
| 缺陷预测替代实际执行 | 它只用于排序优先级 |
| 日志分析做根因定论 | 只给异常线索，定论靠 `ott triage` + 证据 |
| 生成真实个人数据 | 全部合成，邮箱用 example.com，手机号用 1380000xxxx |
