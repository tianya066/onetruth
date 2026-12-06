---
name: ott-casegen
description: 从需求文档/接口文档生成可追溯的测试用例草稿。当用户说「根据需求生成用例」「把这个接口文档变成用例」时使用。
---

# ott-casegen

## 何时用
- 有需求文档或 OpenAPI，需要快速得到用例草稿。
- 想先看「有哪些点没写清」。

## 何时不用
- 要判断测试是否通过 → `ott run` + `ott report`。
- 要定位失败原因 → `ott-triage`。

## 前置检查
1. `ott doctor` 里有 Python 即可（不需要模型）。
2. 输入文件存在：需求 `.md/.txt/.docx` 或 OpenAPI `.json/.yaml`。
3. 没有输入就先 `ott ingest`，不要凭空生成。

## 步骤
1. `ott ingest <需求文档>`（可多次，points 累积）。
2. `ott ingest <openapi.json>`（有契约就摄取，断言才有依据）。
3. `ott casegen --depth standard` → 生成 `.onetruth/cases/draft.json`。
4. 读 `open_questions`：`blocking` 的**先问用户**，不要自己补规则。
5. 用户确认后 `ott casegen --accept` 入库。
6. `ott trace` 确认链完整（每条用例都有 source_point）。

## 输出
| 文件 | 说明 |
|---|---|
| `.onetruth/points/points.json` | 需求点（含 anchor） |
| `.onetruth/cases/draft.json` | 草稿 + 待确认项 |
| `.onetruth/cases/cases.json` | 评审后入库 |

## 护栏
- 草稿未经确认**不许**入库、不许说「已覆盖」。
- 不许编业务规则；文档没写的进 `open_questions`。
- 每条用例必须带 `source_point` 与 `anchor`，否则 `ott trace` 会报断链。
- 写操作用例必须带 `readback`，没有就标为待补。
