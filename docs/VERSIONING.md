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
5. 发布到 PyPI（Trusted Publishing，不需要 token）。

## 每次发版必须同步的对外材料

代码发出去只是完成一半。以下三项必须与版本一起更新，否则对外呈现会落后于实际能力：

| 材料 | 检查点 |
|---|---|
| `README.md` | 版本徽章、安装命令、能力地图、命令表、路线图 |
| `README.en.md` | 与中文版同步（徽章由 `bump.py` 一并更新） |
| `docs/INDEX.md`（文档站首页） | 安装命令、能力地图、最近更新、导航链接 |

发版后**实际打开线上站点核对**，不要只看构建成功：

```bash
ott site --out site          # 本地构建
curl -s https://tianya066.github.io/onetruth/ | grep -q "pip install onetruth"
```

Pages 由 `.github/workflows/pages.yml` 在 `docs/` 变更时自动部署，通常 30 秒生效。

## PyPI 发布

### 方式一：Trusted Publishing（推荐，无密钥）

仓库所有者一次性配置：

1. 登录 <https://pypi.org>；
2. 若项目尚未存在，用 **Publishing → Pending publisher** 新建，填：

   | 字段 | 值 |
   |---|---|
   | PyPI Project Name | `onetruth` |
   | Owner | `tianya066` |
   | Repository name | `onetruth` |
   | Workflow name | `release.yml` |
   | Environment name | `pypi` |

3. 保存后，推送 `v*` tag 或手动触发 `release` workflow，`publish-pypi` job 会用 OIDC 自动发布。

优点：仓库里不存任何长期凭据；缺点：首次需要在 PyPI 网页配置一次。

### 方式二：API token（应急）

```bash
python -m build
TWINE_USERNAME=__token__ TWINE_PASSWORD=<token> \
  python -m twine upload dist/*
```

token 必须形如 `pypi-AgEIcHlwaS5vcmc...`（100+ 字符）。**长度明显偏短、或前缀是 `pypi_` 的都不是有效 token**——上传会返回 `403 Invalid or non-existent authentication information`。

首次发布时 token 的 Scope 必须选 **Entire account**；项目创建后才可改为项目级 token。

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
