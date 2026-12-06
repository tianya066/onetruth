---
name: ott-triage
description: 对失败的用例给出根因候选与下一步动作，基于证据，不下判定。当用户问「这条为什么失败」时使用。
---

# ott-triage

## 何时用
- `ott run` 之后有 FAIL，需要知道是产品问题还是环境问题。
- 同一用例时好时坏，怀疑 flaky。

## 何时不用
- 还没跑过 → 先 `ott run`。
- 要改判定结论 → 归因不负责判定，判定在台账。

## 前置检查
1. 有运行记录：`.onetruth/runs/<run-id>/summary.json`。
2. 有证据文件：`.onetruth/runs/<run-id>/evidence/`。

## 步骤
1. `ott triage` —— 规则归因（无需模型）；有模型时给更细根因。
2. 读 `.onetruth/runs/triage-<run-id>.json`：
   - `candidates[].class`：`product_defect` / `env_issue` / `data_issue` / `test_defect` / `flaky` / `unknown`
   - `evidence_refs`：指向具体证据，**必须能点开**
3. 按分类给下一步：
   | 分类 | 下一步 |
   |---|---|
   | product_defect | 带上期望/实际与证据给研发 |
   | env_issue | 修环境后重跑，不改判定 |
   | data_issue | 补数据后重跑 |
   | test_defect | 改用例，不改产品结论 |
   | flaky | 标 FLAKY 隔离，不计入通过率分母 |
   | unknown | 说明缺哪条证据，再补一次运行 |

## 输出
```
用例：<case_id>
分类：<class>（confidence）
根因：<cause>
证据：<evidence_refs>
下一步：<next_action>
```

## 护栏
- 禁止说「测试通过」或「是 bug」这种结论；只说分类与建议。
- `unknown` 时必须写清缺什么证据。
- 不许在没有 evidence_refs 的情况下给根因。
