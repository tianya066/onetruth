# Web、H5 与原生 APP 测试

## 先分清三种目标

| 目标 | 被测对象 | 执行方式 | 能证明什么 |
|---|---|---|---|
| `web` | 桌面浏览器中的网站 | Playwright Chromium | 浏览器 DOM、交互、console、请求失败 |
| `h5` | 手机尺寸下的网站 | Playwright 设备上下文 | 视口、UA、touch 模拟；不是原生设备验收 |
| `app-android` | 原生 Android App | Appium + UiAutomator2 + adb | Android 原生控件与模拟器/真机交互 |
| `app-ios` | 原生 iOS App | Appium + XCUITest + macOS/Xcode | iOS 原生控件与 Simulator/真机交互 |

Web/H5 的 Chromium 手机模拟不能代替 Appium 原生 App 测试。

## 先做静态校验（不需要设备）

设备、Appium、模拟器都没准备好时，先把用例本身检查对：

```bash
ott app examples/unified-app-demo.json
```

它会逐条检查，**不启动模拟器、不连接 Appium**：

- Android 是否声明了 `package` + `activity`（或 `app` + `allow_install`）
- iOS 是否声明了 `bundle_id`（或 `app` + `allow_install`）
- 动作是否支持、`expect_text` / `expect_value` 是否带 `value`
- 写操作是否有 `readback` 声明，且最后一次写之后有回读断言
- 坐标定位是否被用在了写操作上

占位符（如 `[APP_PACKAGE]`）会被判为「未配置」，不会被当成合法值放行。这是模板和可执行用例的分界线。

命令末尾还会只读探测环境就绪度（adb 路径、Appium CLI、Appium Server 是否在跑），同样不会启动任何程序。

## Web / H5 证据

```bash
ott run-unified examples/unified-demo.json --targets web,h5
```

每条用例单独建立 browser context，避免 cookies/localStorage 从前一条漏到下一条。运行目录：

```text
.onetruth/runs/<run-id>/web/<case-id>/
  step-001-before.png
  step-001-after.png
  final.png
  trace.zip                  # 仅明确开启时
```

H5 证据写到 `h5/<case-id>/`，并在证据中记录设备 profile（iPhone / Android / Tablet）。
Browser events 收集 console error、page error、失败请求与 HTTP 4xx/5xx；URL 中常见 token/key/secret/password 查询值会遮蔽。

Playwright Trace 可记录 DOM 快照与交互输入，默认关闭。仅在隔离测试数据中开启：

```bash
ott run-unified examples/unified-demo.json --targets web --capture-trace
```

或在单条 Web/H5 binding 里声明 `"capture_trace": true`。Trace 与截图保存在本地运行目录，避免把测试输入提交到 Git。

## 原生 Android

### 环境准备

Windows：

```powershell
winget install Google.PlatformTools
npm install --global appium
appium driver install uiautomator2
appium --address 127.0.0.1 --port 4723
adb devices -l
```

设备必须显示为 `device`，并已通过 USB debugging 授权。可以使用 Android Studio Emulator 或已连接的测试手机。

### 用第三方模拟器（以 MuMu 为例）

没有真机时，MuMu、夜神、雷电等安卓模拟器都能作为 Android 目标，前提是**把它的 adb 端口接通**。关键点是模拟器「管理器在跑」不等于「安卓实例在跑」：

```powershell
$mm  = "D:\MuMuPlayer\nx_main\MuMuManager.exe"
$adb = "D:\MuMuPlayer\nx_device\15.0\shell\adb.exe"

# 1) 启动实例并等它真正起来（冷启动约 40-60 秒）
& $mm control -v 0 launch
& $mm info -v 0 | Select-String 'is_android_started'   # 必须是 true

# 2) 让管理器接好 adb，返回里带真实端口
& $mm adb -v 0 -c "connect"      # {"adb_host":"127.0.0.1","adb_port":16384,...}
& $adb devices -l                # 应出现 127.0.0.1:16384  device

# 3) 把模拟器自带 adb 放到 PATH 前面，避免与系统 adb 版本冲突
$env:PATH = "D:\MuMuPlayer\nx_device\15.0\shell;$env:PATH"
```

随后按下面的方式用 `--udid 127.0.0.1:16384` 指定该设备。

三点提醒：

- 模拟器 ABI 常为 `x86_64`，只带 `arm64-v8a` 原生库的 APK 会装不上或运行崩溃。
- 模拟器不是真机：性能数据、渲染与传感器行为不能作为真机结论，报告里要标注环境。
- 多实例时端口按 `16384 + 32 × 实例号` 推算，但**以 `adb connect` 返回的 `adb_port` 为准**。

### 已安装 App

把示例中的占位符换成目标应用的 application id 与 launcher activity：

```json
{
  "id": "APP-HOME-01",
  "title": "首页标题显示",
  "source_point": "REQ-APP-01",
  "targets": ["app-android"],
  "bindings": {
    "app-android": {
      "package": "org.example.app",
      "activity": ".MainActivity",
      "steps": [
        {"action": "expect_visible", "locate": {"accessibility_id": "home-title"}},
        {"action": "expect_text", "locate": {"accessibility_id": "home-title"}, "value": "Home"}
      ]
    }
  }
}
```

运行：

```bash
ott run-unified cases.json --targets app-android --udid DEVICE_SERIAL
```

也可使用 `--appium-url http://127.0.0.1:4723`、`--udid DEVICE_SERIAL`，或环境变量
`ONETRUTH_APPIUM_URL` / `ONETRUTH_APPIUM_UDID`。

如果 `adb` 不在 PATH（模拟器通常自带一份），用 `ONETRUTH_ADB_PATH` 指向它：

```powershell
$env:ONETRUTH_ADB_PATH = "D:\MuMuPlayer\nx_device\15.0\shell\adb.exe"
```

不需要改全局 PATH，也不会影响系统里其他 adb 版本。

### 显式安装 App

用例提供本机 `.apk` 时，必须加 `"allow_install": true`。成功安装后会保留设备上的 App；OTT 不会卸载它，也不会清除 app data。

### 写操作与回读

用例标记 `"write": true` 时，必须同时提供 `readback` 声明，并在最后一次写动作后放一条实际断言：

```json
{
  "write": true,
  "readback": "保存后列表显示新条目",
  "steps": [
    {"action": "click", "locate": {"accessibility_id": "save"}},
    {"action": "expect_text", "locate": {"accessibility_id": "saved-item"}, "value": "新条目"}
  ]
}
```

只有文字说明没有执行断言时，结果为 `BLOCKED`。坐标定位不作为 Appium 定位策略；原生 UI 优先使用 accessibility id/resource id，避免设备尺寸、方向与键盘造成误点。

## 原生 iOS

仅 macOS 支持 XCUITest：安装 Xcode 与命令行工具，安装 Appium/XCUITest driver，并启动可用 Simulator。以下步骤需在 macOS 测试节点执行。

```bash
xcode-select --install
npm install --global appium
appium driver install xcuitest
xcrun simctl list devices available
appium --address 127.0.0.1 --port 4723
ott run-unified cases.json --targets app-ios --udid SIMULATOR_UDID
```

binding 使用 `bundle_id` 指向已安装 App；若提供 `.app` 安装包，需显式 `allow_install: true`。
当前工作机为 Windows，因此 iOS 示例只做编译与缺能力语义检查；真机/Simulator 执行需配置 macOS CI runner。

## 七态与缺口

| 情况 | 状态 |
|---|---|
| Appium/adb/driver/设备缺失 | `NOT_RUN`，附具体前置原因 |
| Appium session/capability 设置不匹配 | `BLOCKED` |
| 元素未命中或业务断言不符 | `FAIL` |
| 执行完成且断言、截图证据到位 | `PASS` |
| 用户显式写操作但没有可执行 readback | `BLOCKED` |

本机未连接设备时，协议模拟单测只能证明 OTT 与 WebDriver 接口的交互，不构成真机行为验收。原生回归应记录设备/系统版本、App build、Appium 与 driver 版本。
