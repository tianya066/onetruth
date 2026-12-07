# 数据库只读断言

## 为什么单独做

接口返回 200 不代表数据对。金额、汇总、状态机、孤立外键这些问题只有在库层面才看得见。
但库又是最危险的地方——一条误执行的 `DELETE` 能毁掉整个测试环境。

所以这个适配器的核心不是「能查」，而是**只能查**。

## 三层只读保证

| 层 | 机制 | 拦什么 |
|---|---|---|
| 语法白名单 | 只接受 `SELECT` / `WITH` / `PRAGMA` / `EXPLAIN` 开头 | `DELETE`、`UPDATE`、`DROP`… |
| 关键字扫描 | 正文含 `insert`/`update`/`delete`/`drop`/`alter`/`create`/`replace`/`truncate`/`attach`/`detach` 即拒绝 | `SELECT 1; DELETE ...` 这类夹带 |
| 连接级只读 | SQLite 以 `mode=ro` 打开 | 即使前两层被绕过，驱动层仍然写不进去 |

三层是叠加的，不是三选一。任何一条不满足就 `BLOCKED`，不执行。

## DSN 规则

与 SQLAlchemy 一致：

| DSN | 实际路径 |
|---|---|
| `sqlite:///relative.db` | 当前目录下的 `relative.db` |
| `sqlite:///./a.db` | `./a.db` |
| `sqlite:///C:/data/x.db` | `C:\data\x.db` |
| `sqlite:////home/x.db` | `/home/x.db`（四个斜杠才是绝对路径） |
| 直接给路径 | 原样使用 |

> 这个规则踩过坑：`sqlite:///./a.db` 曾被解析成绝对路径 `/a.db`，导致「文件不存在」的假象。

## 用例格式

```json
{
  "id": "DB-DUP-01",
  "title": "用户邮箱应唯一",
  "source_point": "REQ-db-01",
  "checks": [
    {
      "sql": "SELECT email, COUNT(*) c FROM users GROUP BY email HAVING c > 1",
      "expect": { "row_count": 0 }
    }
  ]
}
```

### 支持的断言

| 字段 | 含义 |
|---|---|
| `row_count` | 精确行数，常用于「应为 0 行」 |
| `min_rows` / `max_rows` | 行数区间 |
| `values` + `column` | 某列的取值集合必须完全一致 |
| `unique` | 某列不允许重复 |

结果里会带上 `columns` 和 `rows`（上限 500 行），报告可回看具体数据。

## 用法

```bash
ott db --demo                                  # 内置示例库（含 2 个已知缺陷）
ott db --dsn sqlite:///./test.db --cases db-cases.json
ott db --dsn sqlite:///./test.db --cases db-cases.json --json
```

示例输出：

```
[FAIL]    DB-DUP-01     用户邮箱应唯一 — 第 1 条：期望 0 行，实际 1 行
[FAIL]    DB-ORPHAN-02  订单必须指向存在的用户 — 第 1 条：期望 0 行，实际 1 行
[PASS]    DB-SUM-03     汇总表与明细一致 — 只读断言全部通过
[BLOCKED] DB-READONLY-04 写语句必须被拒绝 — 只允许只读语句（...），收到：delete
```

最后一条是关键：**它被 BLOCKED 才是对的**。如果用例真被写成功了，说明只读门禁失效。

## 其他数据库

MySQL / Postgres 当前返回 `NOT_RUN` 并提示安装对应驱动（v0.6 接入）。
不会假装执行，也不会静默跳过。

## 不覆盖

- 数据修复与造数（只读，不写）。
- 跨库 JOIN。
- 大表全扫描（有 500 行上限，超出截断且会在证据里体现）。
