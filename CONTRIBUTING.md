# 贡献指南

## 三条底线

1. **不许加入「看起来通过」的逻辑。** 任何让 `BLOCKED` / `NOT_RUN` 变成 `PASS` 的改动一律拒绝。
2. **不许引入真实业务数据。** 示例一律使用中性领域（任务 / 文章 / 短链接 / 待办）。
3. **不许破坏可追溯。** 用例没有 `source_point`、PASS 没有证据、写操作没有 `readback` —— `ott trace` 会失败，PR 也不会通过。

## 开发

```bash
git clone https://github.com/tianya066/onetruth.git
cd onetruth
pip install -e .
python -m unittest discover -s tests -v
ott init demo && ott run --demo && ott trace
```

## 提交前自检

| 检查 | 命令 |
|---|---|
| 单测 | `python -m unittest discover -s tests` |
| 端到端 | `ott init demo && ott run --demo && ott trace` |
| agent（无模型） | `ott do "跑一次冒烟" --demo --no-ai` |
| 无真实数据 | 检查 diff 里没有公司名、真实账号、真实业务规则 |

## 提交信息

```
<type>(<scope>): <subject>

feat:     新功能
fix:      修复
docs:     文档
refactor: 重构（无行为变化）
test:     测试
chore:    杂项
```

## 新增适配器

1. 在 `src/onetruth/adapters/<name>.py` 实现：`prepare()` / `execute()` / `verify()` / `collect_evidence()` / `cleanup()`。
2. 缺工具时**必须**返回 `NOT_RUN` 或 `BLOCKED`，并写明原因；不许静默跳过。
3. 补 2 条测试：一条正常路径、一条缺前置时阻塞。
4. 在 `docs/PRD.md` 与 `ROADMAP.md` 更新状态。

## 发布

见 [docs/VERSIONING.md](docs/VERSIONING.md)。发布前必须跑全量测试；`release.yml` 会再跑一次，测试不过不发版。
