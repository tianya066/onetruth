# 版本与发布

## 版本号

语义化版本 `MAJOR.MINOR.PATCH`：

| 变更 | 版本位 | 例子 |
|---|---|---|
| 破坏兼容（CLI 参数、数据格式、状态语义） | MAJOR | 0.x 阶段用 MINOR 代替 |
| 新功能、新适配器、新状态 | MINOR | `0.1.0 → 0.2.0` |
| 修复、文档、无行为变化的重构 | PATCH | `0.2.0 → 0.2.1` |

## 一次发布怎么做

```bash
python scripts/bump.py minor "多端适配：Web/H5/小程序"
git add -A
git commit -m "chore(release): v0.2.0 - 多端适配"
git tag -a v0.2.0 -m "v0.2.0"
git push && git push --tags
```

推送 tag 后 `.github/workflows/release.yml` 会：

1. 跑全量测试（**测试不过不发版**）。
2. 构建 wheel 与 sdist。
3. 校验 wheel 里包含 `onetruth/prompts/`（防止 package-data 漏打）。
4. 用 `CHANGELOG.md` 作为正文创建 GitHub Release。

## 自动化边界

| 已自动 | 仍需人工 |
|---|---|
| 改版本号、迁移 changelog 段落 | 决定这次是 MINOR 还是 PATCH |
| 测试、构建、校验、发 Release | 确认 CHANGELOG 描述准确 |
| CI 在每次 push / PR 跑测试 | 合并 PR 的判断 |

**不自动打 tag**：发布是人做的决定，自动化只负责「不让人忘记步骤」和「不让测试没过的版本上线」。

## CI 门禁

`.github/workflows/ci.yml` 在 3.11 / 3.12 上执行：

```
unittest → ott doctor → ott init demo → ott run --demo → ott trace → ott do --no-ai
```

任何一步失败都不允许合并。
