# ONE TRUTH · OTT

**No pass without proof.**
一个开源、自托管、项目无关的**可审计测试平台**：需求/接口文档 → 用例 → 执行 → 七态判定 → 证据 → 报告 → 上线建议。

> 当前版本 **v0.1.0（骨架）**：已跑通「文档摄取 → 用例草稿 → 执行 → 七态报告」最小闭环。
> 多端适配（Web/H5/小程序/APP）、AI 生成、上线建议在路线图中。

## 三条命令

```bash
pip install -e .
ott doctor
ott init demo
ott run --demo
```

`ott run --demo` 会启动一个内置示例服务（带 3 个已知缺陷），跑完后在 `.onetruth/runs/<run-id>/report.md` 生成报告。

## 它解决什么

| 常见问题 | OTT 的做法 |
|---|---|
| 跳过被算成通过 | 七态判定：`PASS / FAIL / BLOCKED / NOT_RUN / OBSERVATION / NON_DEFECT / KNOWN_GAP` |
| HTTP 200 就算成功 | 断言必须含业务码 / 状态推进 / 回读 |
| 报告数字对不上 | 报告从台账渲染，可逐条回算 |
| 缺陷找不到出处 | 每条用例带 `anchor`，可回到原文第几节第几行 |
| 文档改版后不知道跑什么 | 受影响用例标 `stale`，只跑最小回归集 |

## 命令

| 命令 | 作用 |
|---|---|
| `ott doctor` | 环境体检（可用 / 降级 / 阻断） |
| `ott init demo` | 初始化示例项目 |
| `ott ingest <path>` | 摄取需求文档（md/txt/docx）或 OpenAPI（json） |
| `ott casegen` | 从需求点生成用例草稿（无 AI 也可用） |
| `ott run` | 执行用例，产出七态结果与证据 |
| `ott report` | 从台账渲染报告 |
| `ott trace` | 断链检查（无用例的结果 / 无证据的 PASS） |

## 目录

```
src/onetruth/       CLI、摄取、用例、执行、报告
prompts/            提示词资产（v1，版本化）
skills/             可复用 skill（qa-casegen 等）
demo/               中性示例：任务管理 API + 需求文档
docs/               PRD / ADR / 数据模型 / API 契约
```

## 边界

- 不含任何具体公司、行业或真实业务数据；示例一律使用中性领域。
- 写操作默认拒绝执行，需显式确认。
- 没有 AI Key 时全部功能可用（手工模式）。

## License

MIT
