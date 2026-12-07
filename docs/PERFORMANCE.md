# 性能测试（k6）

## 为什么用 k6

- 单二进制，`winget` / `brew` / `snap` 一条命令装完；
- 阈值（thresholds）是**一等公民**，天生适合「判定」而不是「看一眼图表」；
- 能导出 `--summary-export` JSON，结果可进台账。

## 设计：脚本可生成，判定可离线验证

适配器拆成两半：

| 部分 | 需要 k6 | 说明 |
|---|---|---|
| `build_script(cases)` | 否 | 把声明式场景编译成 k6 脚本，可单测 |
| `evaluate(summary, thresholds)` | 否 | 用 k6 的阈值表达式判定 PASS/FAIL，可单测 |
| `run(cases, base_url)` | 是 | 真正执行；缺 k6 时全部 `NOT_RUN` |

这样即使机器上没装 k6，「阈值表达式解析对不对」也能被测试覆盖。

## 用例格式

```json
{
  "id": "PERF-HOME-01",
  "title": "首页 P95 < 800ms",
  "target": "perf",
  "source_point": "REQ-perf-01",
  "scenario": {
    "vus": 10,
    "duration": "30s",
    "requests": [
      { "method": "GET", "url": "/api/home", "name": "home", "expect_status": 200 }
    ]
  },
  "thresholds": {
    "http_req_duration": ["p(95)<800"],
    "http_req_failed": ["rate<0.01"]
  }
}
```

## 用法

```bash
ott perf --demo                     # 对内置示例服务压 3 秒
ott perf --base-url https://staging.example.com --cases perf.json
ott perf --demo --json              # 机器可读
```

缺 k6 时：

```
[NOT_RUN] PERF-HEALTH-01 健康检查 P95 < 500ms — k6 未安装（winget install k6.k6 / …）
```

**性能没跑，就不能算通过**——这条和其他端一致。

## 阈值表达式

### k6 自己给了判定，就别重算

k6 v2.x 的 `--summary-export` 是**扁平结构**，并且每个 metric 自带 `thresholds`：

```json
{
  "metrics": {
    "http_req_duration": {
      "p(95)": 1.03, "avg": 0.65,
      "thresholds": { "p(95)<0.0001": true }
    }
  }
}
```

**`true` 表示阈值被击穿**（与 k6 退出码 99 对应），不是「通过」。
适配器优先采信这张表；只有在没有 `thresholds` 时才自己按表达式计算。

> 这个语义通过一次故意失败的阈值实测确认过——文档没写清，猜错就会把失败读成通过。

旧版 k6 是嵌套 `values` 结构，适配器两种都支持。

支持 k6 的常用写法：

| 写法 | 含义 |
|---|---|
| `p(95)<500` | 95 分位低于 500ms |
| `avg<200` | 平均低于 200ms |
| `rate<0.01` | 失败率低于 1% |
| `count>100` | 计数大于 100 |

支持 `<` `<=` `>` `>=`。

## 判定规则

| 情况 | 判定 |
|---|---|
| 全部阈值满足 | PASS |
| 任一阈值不满足 | FAIL（原因里列出具体指标与实测值） |
| summary 里缺少指标 | FAIL（不能因为缺数据就说好） |
| 没有 thresholds 但有 checks | 按 checks 通过率：100% PASS，否则 FAIL |
| 两者都没有 | OBSERVATION（没有判定依据） |

## 不覆盖

- 分布式压测（单机 k6）。
- 长时间稳定性（soak）与尖峰（spike）需要单独编排。
- 前端性能指标（LCP/CLS）属于浏览器侧，走 H5/Web 适配器。
