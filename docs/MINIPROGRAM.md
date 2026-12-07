# 微信小程序适配

## 路线变了：用官方 `wechatide` Skills，而不是自己包一层

2026-11 微信开发者工具开放了 **Skills**：一套可操作、可调试、可验证的小程序开发能力，通过 `wechatide` CLI 暴露给 Agent。

所以本项目的适配器**不自己实现自动化协议**，只做三件事：

1. 发现并解析官方导出的 skill 目录（`wechatide-tools/references/tools.yaml`）；
2. 校验工具名与参数（**绝不编造**）；
3. 把调用结果映射到七态判定。

> 官方文档明确写着：「工具名与参数结构以 tools.yaml 为准，不要自行编造」。我们把这条变成了代码约束。

## 前置

| 项 | 要求 |
|---|---|
| 开发者工具 | Nightly Electron Build **2.02.2607032+** |
| CLI | 安装后自动注册 `wechatide` 到 PATH |
| Skill | 终端执行 `wechatide`，导出 Skill 路径；或菜单「导出开发者工具 Skill」 |
| 登录 | 必须在工具内扫码登录 |
| 项目 | 根目录含 `project.config.json`，`appid` 不能为空或 `touristappid` |

检查：

```bash
ott mp --project <小程序项目路径>
```

输出示例（本机实测）：

```
wechatide：D:\微信web开发者工具\wechatide.CMD
skill：…\wechatide-skill（version=0.3.15，工具 53 个）
登录态：已登录
结论：前置齐备，可执行小程序用例
```

## 交互模型：pending + taskId

这是接入时最容易漏的一点：**需要人操作的动作不会立刻成功**，而是返回：

```json
{"ok": true, "result": {"success": true, "status": "pending",
 "taskId": "auth_...", "message": "Waiting for user authorization."}}
```

然后用 `polling_task_result --taskId ...` 查询。

OTT 的处理：

| 状态 | 判定 |
|---|---|
| `pending` | **BLOCKED**，并带上 taskId 与「请在开发者工具中允许 OneTruth」 |
| `success: false` | FAIL |
| `success: true` | 继续比对用例里声明的 `expect` |

设置 `ONETRUTH_MP_POLL_SECONDS=60` 可以自动轮询等待，默认 0（不阻塞，直接报 BLOCKED 让人去点）。

## 用例格式

小程序用例**必须显式声明 tool 与 args**——适配器不猜参数：

```json
{
  "id": "MP-HOME-01",
  "title": "首页加载并截图",
  "target": "mp-wechat",
  "source_point": "REQ-mp-01",
  "steps": [
    { "tool": "open_project_window", "args": { "project": "D:/proj/shop" } },
    { "tool": "simulator_open_page", "args": { "project": "D:/proj/shop", "page": "pages/index/index" } },
    { "tool": "simulator_screenshot", "args": { "project": "D:/proj/shop", "path": "out/home.jpg", "wait": 3 } }
  ]
}
```

`expect` 用于断言返回字段：

```json
{ "tool": "get_simulator_console", "args": {"project": "...", "command": "grep -i error"},
  "expect": {"success": true} }
```

## 本机实测踩到的坑

| 现象 | 真实原因 | 处理 |
|---|---|---|
| 文档写 `check_devtools_status`，实际不存在 | 文档页与安装版本不同步 | 工具 id 以 tools.yaml 为准：`check_wechatide_status` |
| `wait` 传 3000 被拒 | 单位是**秒**，范围 0–10 | 传 3 |
| 截图存成 `.png`，读图工具报格式不符 | 工具实际返回 **JPEG** | 适配器按文件头校正扩展名 |
| 首次调用返回 `pending` | 需要用户在弹窗里授权 `clientName` | 记 BLOCKED，附 taskId |
| `tools.yaml` 实际是 JSON | 扩展名误导 | 按 JSON 解析 |

最后两条尤其说明一件事：**文件名和扩展名都不可信，要看内容**。

## 实测记录

2026-12-07 在本机对 `D:\My_toolbox\vnc\发卡小程序前端`（appid `wxd893e5f180c69b75`）验证：

| 步骤 | 结果 |
|---|---|
| `check_wechatide_status` | success，`versionRelation: equal`，已登录 |
| `open_project_window` | success，`winId=s1` |
| `simulator_screenshot` | success，输出 319×691 画面（真实渲染） |

## 不覆盖

- 真机调试（需要手机与同一网络）。
- 云开发写操作（`cloud_db_write_*` / `cloud_manage_*`）默认不调用，涉及数据变更。
- 体验版上传（`upload`）需要显式确认与版本号。
