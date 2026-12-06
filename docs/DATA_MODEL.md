# 数据模型

## 目录即数据库

v0.1 不使用数据库，项目状态就是 `.onetruth/` 下的文件。这样 clone 即可查看、diff、审计。

```
.onetruth/
  project.json                 # 项目元数据
  sources/<source_id>/meta.json    # 原文路径 + SHA-256 + 版本
  parsed/<source_id>/source.json | endpoints.json
  points/points.json           # 需求点（含 anchor）
  cases/draft.json             # 草稿（未评审）
  cases/cases.json             # 入库用例
  runs/<run_id>/summary.json   # 七态结果
  runs/<run_id>/evidence/*.json # 每条断言一份证据
  runs/triage-<run_id>.json    # 根因候选
  reports/report-<run_id>.md   # 报告（从台账渲染）
  agent/<session>.jsonl        # agent 决策日志
```

## 实体

### RequirementPoint
| 字段 | 说明 |
|---|---|
| `id` | `REQ-01` / `API-03-HAPPY` |
| `title` | 原子需求点 |
| `type` | functional / exception / boundary / permission / concurrency / data-consistency |
| `source_id` | 来源文档 |
| `anchor` | `{source, section, line}` —— 反向追溯的锚点 |
| `quote` | 原文片段 |

### Case
| 字段 | 说明 |
|---|---|
| `id` | 用例编号 |
| `target` | api / web / h5 / mp-wechat / app-android / perf |
| `write` | 是否有副作用 |
| `readback` | 写后回读方式（写操作必填） |
| `cleanup` | 清理方式（可为 null，进待确认项） |
| `steps[]` | `{method, path, body, expect{status, json, json_has}}` |
| `source_point` | 必填，指向 RequirementPoint |
| `anchor` | 继承自需求点 |
| `needs_review` | 恒为 true（草稿） |

### Result（七态之一）
| 字段 | 说明 |
|---|---|
| `case_id` | 关联用例 |
| `verdict` | PASS / FAIL / BLOCKED / NOT_RUN / OBSERVATION / NON_DEFECT / KNOWN_GAP |
| `reason` | 人可读原因 |
| `evidence[]` | 证据引用（相对路径） |
| `steps[]` | 每步请求/响应/耗时/是否通过 |

### Evidence
| 字段 | 说明 |
|---|---|
| `kind` | http / screenshot / db-read / log |
| `case_step` | 第几步 |
| `path` | `evidence/<case>-stepN.json` |
| `passed` | 该步断言是否通过 |

## 状态机（用例）

```
draft → reviewed → executable
   ↘ open_questions(blocking) 阻塞入库
stale（文档改版）→ 进最小回归集，不删除
```

## 不变式（代码强制）

1. `PASS` 必须有至少一条 `evidence`。
2. `source_point` 为空 → `ott trace` 失败。
3. 写操作无 `readback` → `ott trace` 失败。
4. `BLOCKED / NOT_RUN / KNOWN_GAP` 不进通过率分母。
5. `counts` 之和必须等于 `total`。
