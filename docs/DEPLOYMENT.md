# 安装与部署

## 三条路径，按场景选

| 场景 | 命令 | 适合 |
|---|---|---|
| 已有 Python 3.11+ | `pip install onetruth` | 最快，直接得到 `ott` |
| 想隔离环境 | `pipx install onetruth` | 不污染全局 site-packages |
| 要最新开发版 | `pip install git+https://github.com/tianya066/onetruth.git` | 抢先体验未发版改动 |
| 不想装 Python | `docker build -t onetruth/ott . && docker run --rm -v "$PWD:/work" onetruth/ott run --demo --expect-fail` | 演示、CI、干净机器 |

可选依赖：

```bash
pip install "onetruth[postgres]"   # 团队报告服务用 Postgres 存储
pip install "onetruth[yaml]"       # 用例文件用 YAML
```

开发用：

```bash
git clone https://github.com/tianya066/onetruth.git
cd onetruth
python -m pip install -e .
ott doctor
```

## 环境体检：缺什么、怎么装

`ott doctor` 每个降级项都会给出**当前平台**的安装命令。机器可读版本：

```bash
ott doctor --json | jq '.checks[] | select(.status != "可用") | {item, install}'
```

| 组件 | 缺失后果 | 一键安装（Windows / macOS / Linux） |
|---|---|---|
| Python 3.11+ | **阻断** | `winget install Python.Python.3.12` / `brew install python@3.12` / `apt install python3.12` |
| git | 降级 | `winget install Git.Git` / `brew install git` / `apt install git` |
| node 20+ | Web 可用、小程序阻断 | `winget install OpenJS.NodeJS.LTS` / `brew install node@20` / nodesource 脚本 |
| playwright | UI 用例不可用 | `pip install playwright && playwright install --with-deps chromium` |
| docker | 仅容器模式受影响 | `winget install Docker.DockerDesktop` / `brew install --cask docker` / `get.docker.com` |
| k6 | 性能用例 `NOT_RUN` | `winget install k6.k6` / `brew install k6` / `snap install k6` |
| adb | Android 阻断 | `winget install Google.PlatformTools` / `brew install android-platform-tools` / `apt install android-tools-adb` |
| 微信开发者工具 9420 | 小程序 `BLOCKED` | 工具内：设置 → 安全 → 开启服务端口 |
| 模型端点 | AI 关闭，手工模式可用 | `ollama pull qwen2.5:7b` + `ONETRUTH_LLM_BASE_URL` |

**降级不等于不能用**：缺 k6 时性能用例记 `NOT_RUN` 并说明原因，不会伪造结果。

## Docker

```bash
docker build -t onetruth/ott:dev .
docker run --rm -v "$PWD:/work" onetruth/ott:dev doctor
docker run --rm -v "$PWD:/work" onetruth/ott:dev run --demo --expect-fail
docker run --rm -v "$PWD:/work" onetruth/ott:dev secure --demo
```

镜像以非 root（uid 10001）运行；状态写入挂载进来的 `.onetruth/`，证据不会随容器消失。

`docker compose up` 直接跑示例；`docker compose --profile scan up` 跑安全扫描。

## CI

```yaml
- uses: actions/checkout@v4
- uses: actions/setup-python@v5
  with: { python-version: "3.12" }
- run: pip install -e .
- run: python -m unittest discover -s tests -v
- run: ott eval
- run: ott init demo && ott run --demo --expect-fail && ott trace
- run: ott secure --demo
```

`--expect-fail` 是关键：示例里故意有失败用例，它是被测对象，不是构建错误。

## 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| `ott: command not found` | 没装或 PATH 未刷新 | 重新 `pip install -e .`，重开终端 |
| `当前目录不在 OTT 项目内` | 没初始化 | `ott init demo` 或 `ott init <项目名>` |
| Windows 控制台乱码 | 编码非 UTF-8 | CLI 已自动 reconfigure；仍乱码时 `chcp 65001` |
| AI 一直不启用 | 未设置 `ONETRUTH_LLM_BASE_URL` | `ott doctor --json` 看 `llm` 项 |
| 安全扫描被拒绝（退出码 4） | 缺 scope / 未授权 / 过期 | 按提示补 `scope.json`，见 SECURITY_TESTING.md |
