# 统一用例：一份用例，多端执行

## 要解决的问题

到 v0.8，每一端都能跑了，但用例还是各写各的：

- API 用例是 `{method, path, expect}`
- Web 是 `{action, locate}`
- 数据库是 `{sql, expect}`
- 小程序是 `{tool, args}`
- 性能是 `{scenario, thresholds}`

同一个业务规则「已归档任务不允许编辑」，要在四个文件里重复四遍。改一次需求，四处都要改，还容易漏。

**统一用例层**把这件事变成：写一次，编译到各端，执行后合并成一份台账。

## 结构

```json
{
  "id": "UNI-ARCH-01",
  "title": "已归档任务不允许编辑",
  "source_point": "REQ-02",
  "priority": "P0",
  "type": "exception",
  "write": true,
  "readback": "GET /tasks/1 → status 仍为 archived",
  "targets": ["api", "web", "h5"],
  "bindings": {
    "api": {
      "steps": [{ "method": "PATCH", "path": "/tasks/1",
                  "body": { "title": "changed" }, "expect": { "status": 409 } }]
    },
    "web": {
      "steps": [{ "action": "expect_visible", "locate": { "testid": "save" } }]
    },
    "h5": {
      "steps": [{ "action": "expect_visible", "locate": { "role": "button", "name": "保存" } }]
    }
  }
}
```

| 字段 | 作用 |
|---|---|
| `id` / `title` / `source_point` | 身份与追溯锚点，编译到每个端都保留 |
| `targets` | 这条用例要覆盖哪些端 |
| `bindings.<target>` | 每个端**怎么做** |
| `write` / `readback` | 写操作标记与回读方式，跨端共用 |

## 两条语义（容易搞错）

### 1. 没声明的端不是缺口

只声明 `["api", "web"]` 的用例，不会因为「没有 h5 绑定」被报成缺口——它本来就不在 scope 里。

### 2. 显式要求但没绑定的端，是缺口

`ott compile cases.json --targets api db` 时，某条用例没有 db 绑定 → **GAP**，执行时判 `NOT_RUN` 并写明「用例未声明 db 端」。

**绝不静默跳过。** 这是这个项目所有设计里最一致的一条。

## 命令

```bash
# 只看编译计划（不执行）
ott compile cases.json
ott compile cases.json --targets api web --json

# 跨端执行，合并成一份台账
ott run-unified cases.json --demo
ott run-unified cases.json --demo --targets api web
ott run-unified cases.json --base-url https://app.example.com --targets api web h5
```

示例输出：

```
统一执行 20261207T143946-842d：PASS=6，FAIL=1；通过率 85.7%（7 个投影）
端：api、db、h5、perf、web
报告：.onetruth/reports/report-20261207T143946-842d.md
```

报告会多一列「端」：

| 用例 | 端 | 标题 | 状态 | 原因 |
|---|---|---|---|---|
| `UNI-HEALTH-01` | api | 健康检查可用 | **PASS** | 断言通过，证据已留存 |
| `UNI-ARCH-01` | api | 已归档任务不允许编辑 | **FAIL** | 第 1 步：期望状态 409，实际 200 |
| `UNI-ARCH-01` | web | 已归档任务不允许编辑 | **PASS** | 步骤全部执行且断言通过 |

**同一条用例在两个端得到不同结论**，这正是统一用例的价值：它把「API 层有缺陷、但页面还能用」这种真实情况直接摆出来，而不是藏在两份报告里。

## 编译与执行的分工

| 层 | 职责 |
|---|---|
| `unified.py` | 加载、校验、按端编译（只做复制与检查，绝不生成步骤） |
| `unified_runner.py` | 调度各端适配器，合并结果，写同一份 `summary.json` |
| 各端适配器 | 保持不变，仍接收自己原本的用例格式 |

所以新增一个端，只需要在 `unified.py` 里加一个投影分支，适配器本身不用改。

## 不覆盖

- 跨端**串联**（比如「Web 下单后去数据库验证」）——当前是一条用例内单端执行，跨端链路需要显式编排。
- 端之间的数据传递（Web 创建的 id 传给 API 用例）。
- 用例继承与参数化。

这些是 v0.10 之后的事。当前先把「一份用例多端验证同一个规则」做扎实。
