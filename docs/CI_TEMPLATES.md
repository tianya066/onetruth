# CI 集成模板

把 ONE TRUTH 接进流水线，目标只有两个：**该失败的构建必须失败，失败时证据还在。**

## 现成模板

| 平台 | 文件 | 复制到 |
|---|---|---|
| GitHub Actions | [`ci-templates/github-actions.yml`](../ci-templates/github-actions.yml) | `.github/workflows/one-truth.yml` |
| GitLab CI | [`ci-templates/gitlab-ci.yml`](../ci-templates/gitlab-ci.yml) | `.gitlab-ci.yml` |

两个模板都做同样四件事：装 OTT → `ott doctor` 打印环境 → 跑统一用例 → `ott trace` 查断链 → 上传 `.onetruth/runs` 与 `reports`。

## 退出码语义

这是接 CI 时最容易搞错的地方：

| 结果 | 退出码 | 构建 |
|---|---|---|
| 全部 PASS / OBSERVATION | 0 | 通过 |
| 有 FAIL | 1 | **失败** |
| 全部 BLOCKED / NOT_RUN | 0 | 通过，但报告里明确写「没测什么」 |
| 有回归（`ott diff --strict`） | 1 | 失败 |
| 用法错误 / 不在项目内 | 2 | 失败 |

**BLOCKED 和 NOT_RUN 故意不算失败**：缺浏览器、缺 k6、缺设备属于环境问题，不该让业务提交变红；但它们必须出现在报告和 `ott trace` 里，不能被忽略。

如果你希望「一个 BLOCKED 也不许合并」，加一步 `ott status --json` 自行判断，别改 OTT 的退出码语义。

## 先在 CI 里确认环境

```bash
ott doctor --json
```

输出是机器可读的，可以直接当断言：

```bash
# 要求 Python 与 git 必须可用，否则构建就该红
ott doctor --strict
```

`--strict` 只在**阻断项**存在时非零退出；降级项（缺 k6、缺浏览器）不会让构建失败。

## 证据要留

```yaml
- uses: actions/upload-artifact@v4
  if: always()
  with:
    name: ott-evidence
    path: .onetruth/runs/
```

`if: always()` 是关键——失败时才最需要证据。截图、Playwright Trace、响应体、回读记录都在 `.onetruth/runs/<run-id>/` 下，报告在 `.onetruth/reports/`。

## 跨运行对比（可选）

`ott diff` 需要**两次运行**才能对比。CI 每次跑在干净容器里，默认没有上一轮结果，所以：

- 要么把 `.onetruth/runs` 缓存/持久化下来；
- 要么把每轮的 `summary.json` 上报到 `ott serve`，对比在服务端做。

GitHub Actions 用 `actions/cache` 的示例写在模板注释里。注意 cache 会被淘汰，`ott diff` 因此找不到基线时返回退出码 2，这是「无法对比」，不是回归。

## 只跑该跑的

大项目不必每轮全量：

```bash
ott regress --changed $(git diff --name-only origin/main...HEAD) --json
```

输出是一份建议回归集（带依据），再喂给 `--cases`。它是**建议**，不是保证：AI 与规则都可能漏，关键路径的用例要长期保留在全量里。
