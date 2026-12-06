# ADR · 关键决策记录

## ADR-001 判定七态，而不是 pass/fail

**背景**：多数框架只有 pass/fail/skip，导致「跳过」被折叠成「通过」，或「环境没准备好」被写成「失败」。

**决策**：引入七态，`BLOCKED / NOT_RUN / OBSERVATION / NON_DEFECT / KNOWN_GAP` 与 `PASS / FAIL` 平级。

**后果**：通过率分母只含 `PASS + FAIL + OBSERVATION`；全域跳过时显示 `N/A`。
**备选**：沿用 pass/fail + skip（被否：skip 语义仍会被统计层拍平）。

---

## ADR-002 AI 是插件，不是依赖

**背景**：把模型接进主流程最容易的做法是「没有 Key 就不能用」，这会让「上手即用」直接失败。

**决策**：`LLM.available()` 为假时，agent 走规则回路，所有门禁与台账逻辑不变。

**后果**：CI 无需模型即可全绿；AI 只提升质量与速度。
**备选**：仅 AI 模式（被否：小白第一步就死）、本地模型强依赖（被否：装不上就用不了）。

---

## ADR-003 agent 决定动作，台账决定真值

**背景**：AI agent 容易「声称已通过」。

**决策**：agent 只能选择动作（ingest/casegen/run/triage/report/trace/finish），不能写入判定；判定由 `runner` 依据断言与证据产生。

**后果**：agent 输出可审计（`.onetruth/agent/*.jsonl`），且无法伪造 PASS。
**备选**：让 agent 直接写报告（被否：无法防幻觉）。

---

## ADR-004 用例必须带 anchor

**背景**：报告里的结论要能回到需求原文。

**决策**：摄取阶段每个需求点带 `anchor{source, section, line}`；生成用例时继承；`ott trace` 对无 `source_point` 的用例直接报错。

**后果**：反向追溯成立；代价是用例库对输入质量敏感（文档太烂就出不来点）。
**备选**：只存文档引用（被否：定位不到条款）。

---

## ADR-005 零第三方运行时依赖

**背景**：开源项目最怕「装半天装不上」。

**决策**：核心只用标准库（`urllib` / `http.server` / `zipfile`）；Playwright、Appium、k6 等作为可选适配器。

**后果**：`pip install -e .` 三秒完成；代价是 YAML 契约需要可选 `pyyaml`。
**备选**：requests + fastapi + pydantic（被否：依赖树太重）。

---

## ADR-006 报告从台账渲染，不接受手写

**决策**：`report.render()` 只读 `summary.json`，每个数字可回算。
**后果**：杜绝「手改报告凑绿」；代价是报告样式受限于渲染器。

---

## ADR-007 MCP + Skill 双通道，不绑定单一客户端

**决策**：MCP 暴露 8 个工具；同时提供 `SKILL.md` 约定，Claude Code / Codex / Cursor 等可直接加载。
**后果**：任何 AI 客户端都能用；代价是两套入口需同步维护。
