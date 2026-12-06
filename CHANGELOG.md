# Changelog

本文件格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [Unreleased]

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
