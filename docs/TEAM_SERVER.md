# 团队报告服务

## 一句话

`ott serve` 把本地的运行结果变成一个团队可访问的只读报告站，带令牌权限与审计日志。

## 启动

```bash
ott serve
```

首次启动会生成两个令牌（只显示一次）：

```
只读令牌 VIEW  : xxxxx
上报令牌 WRITE : yyyyy
```

也可以自己指定：

```bash
ott serve --token "$VIEW" --write-token "$WRITE" --port 8787
```

或通过环境变量：`ONETRUTH_VIEW_TOKEN` / `ONETRUTH_WRITE_TOKEN`。

## 权限模型

| 角色 | 令牌 | 能做什么 |
|---|---|---|
| 匿名 | 无 | 只能访问 `/healthz` |
| viewer | `--token` | 读列表、读运行详情、看 HTML 报告 |
| reporter | `--write-token` | viewer 的全部 + `POST /api/runs` 上报 |

刻意只有两个令牌：**读者与写者**。角色越多，配置越容易出错，而实际团队里通常只需要这两种。

## 接口

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/healthz` | 匿名 | 健康检查，返回存储类型 |
| GET | `/` | viewer | HTML 报告列表 |
| GET | `/runs/<run_id>` | viewer | HTML 运行详情 |
| GET | `/api/runs` | viewer | 运行列表（JSON） |
| GET | `/api/runs/<run_id>` | viewer | 单次运行 summary（JSON） |
| POST | `/api/runs` | reporter | 上报一份 summary，最大 8 MB |

示例：

```bash
curl -H "Authorization: Bearer $VIEW" http://127.0.0.1:8787/api/runs

curl -X POST -H "Authorization: Bearer $WRITE" \
     -H "Content-Type: application/json" \
     --data @.onetruth/runs/<id>/summary.json \
     http://127.0.0.1:8787/api/runs
```

## 安全默认

| 措施 | 说明 |
|---|---|
| 只监听回环 | `127.0.0.1` 是默认值；绑定其他地址必须显式 `--allow-remote` |
| 令牌比较 | 使用 `secrets.compare_digest`，避免时序攻击 |
| 上传大小上限 | 8 MB，超过返回 413 |
| 审计日志 | 每次读写都追加到 `.onetruth/team/audit.jsonl` |
| 响应头 | `X-Content-Type-Options: nosniff`、`Cache-Control: no-store` |

对外暴露时，请放在 TLS 反向代理之后，不要直接暴露 uvicorn/内置 server。

## 存储

| 存储 | 状态 | 适合 |
|---|---|---|
| 文件（默认） | 可用，已测 | 单机 / 小团队，结果就是 `.onetruth/runs/` 目录 |
| Postgres | **已在真实实例上验证**（PostgreSQL 17.12 + psycopg 3.3.10） | 多人并发上报、需要集中查询 |

```bash
ott serve --dsn postgres://user:pass@host/db
```

安装驱动：

```bash
pip install "onetruth[postgres]"
```

缺驱动时会**明确说明并回退文件存储**，不会假装连上了。

### 已验证的行为

针对真实 Postgres 跑的集成测试（`tests/test_postgres_integration.py`）覆盖：

| 项 | 结果 |
|---|---|
| 建表 `ott_runs`（JSONB 存 counts/summary） | ✅ |
| 上报 → 列表 → 详情 往返 | ✅ |
| 重复上报同一 `run_id` 时**所有列**都更新（不只 summary） | ✅ 修复后通过 |
| 不存在的 run 返回 `None` / 404 | ✅ |
| 缺 `run_id` 抛 `ValueError` | ✅ |

CI 里用 `postgres:16` service 容器跑同一组测试，不再依赖「我本机能连」。

> 一个真实的教训：最初 `ON CONFLICT` 只更新了 `summary` 列，导致列表页的 `total` / `pass_rate` 永远是第一次上报的值。这个 bug 只有连真实数据库才会暴露——文件存储下每次都是整份覆盖，看不出来。

## 审计日志

```json
{"ts":"2026-12-07T14:50:00+0800","client":"127.0.0.1","role":"viewer","action":"read","detail":"/api/runs"}
```

写入动作记 `upload`，读取记 `read`。日志只追加，不修改。

## 不覆盖

- 用户体系与登录页（只有令牌，没有账号）。
- 报告的按项目/团队隔离。
- 实时推送（刷新页面才看到新运行）。
- 完整的 RBAC。
