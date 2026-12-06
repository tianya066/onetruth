---
name: ott-onboard
description: 接一个新项目做可测性评估：识别被测对象类型、检查环境、给出首批用例建议。当用户说「这个项目能不能测」「帮我接入这个项目」时使用。
---

# ott-onboard

## 何时用
- 刚拿到一个仓库/目录，想知道「能测什么、怎么开始」。
- 准备做测试方案，但还没决定先测哪一层。

## 何时不用
- 已经有用例，只想跑一遍 → 直接用 `ott run`。
- 要判断能否上线 → 用 `ott-release-advice`。

## 前置检查（缺什么就停）
1. 目标目录可读，且路径是绝对的。
2. `ott doctor` 无阻断项；有降级项时要说明「受影响的是哪些端」。

## 步骤
1. `ott doctor` —— 先看环境，别上来就猜。
2. 判断被测对象类型（按特征文件，不猜）：
   | 特征 | 类型 |
   |---|---|
   | `package.json` + `vite/next/nuxt` | Web |
   | `app.json` + `project.config.json` | 微信小程序 |
   | `AndroidManifest.xml` / `.apk` | Android |
   | `openapi.json` / `swagger.json` | 纯 API |
   | 都没有 | **问用户**，不要默认 |
3. 有 OpenAPI 就先摄取：`ott ingest <openapi.json>`，优先做契约用例。
4. 有需求文档再摄取：`ott ingest <requirement.md>`。
5. `ott casegen --depth lite` 出首批草稿（只看覆盖方向，不急着入库）。
6. 汇报：识别到的端、可用工具、建议先跑哪 5 条、明确说「哪些端现在测不了及原因」。

## 输出
```
识别结论：<类型>
可用：<工具列表>
缺口：<缺失工具 + 影响>
首批建议：<5 条用例标题>
```

## 护栏
- 不许猜项目类型；特征不符就问。
- 不许把「降级可用」说成「可用」。
- 不许在没摄取任何输入的情况下宣称「覆盖率」。
