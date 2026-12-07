# 可访问性检查

## 两种模式

| 模式 | 命令 | 能看见什么 |
|---|---|---|
| 静态 | `ott a11y --demo` / `--file page.html` | DOM 结构与属性，无需浏览器 |
| 浏览器 | `ott a11y --url http://…` | 计算样式、真实布局、对比度、焦点 |

静态检查快但看不见「渲染后」的问题；浏览器检查慢但能发现低对比度这类只有渲染后才知道的事。

## 定位

可访问性问题的特点是：**不报错、不影响功能、但把一部分用户挡在门外**。
它们很难在功能测试里被发现，所以需要独立的检查项。

本版做**静态检查**（解析 HTML，不启浏览器），覆盖最容易犯、代价最高的 6 类问题。
真实浏览器下的 axe-core 全量规则在 v0.6 接入。

## 6 条规则

| ID | 规则 | 严重度 | 为什么重要 |
|---|---|---|---|
| `A11Y-LANG-01` | `<html>` 缺少 `lang` | 中 | 读屏软件不知道该用什么语言朗读 |
| `A11Y-IMG-01` | `<img>` 缺少 `alt` | 高 | 图片信息对读屏用户完全丢失 |
| `A11Y-LABEL-01` | 表单控件无可访问名称 | 高 | 控件念不出来，也无法用 `role+name` 定位 |
| `A11Y-NAME-01` | 按钮/链接无可见文本 | 高 | 图标按钮只会被念成「按钮」 |
| `A11Y-HEAD-01` | 标题层级跳跃（如 h1 → h4） | 低 | 读屏导航结构错乱 |
| `A11Y-ROLE-01` | `div` 模拟按钮但缺 `role` | 中 | 键盘不可聚焦、读屏不识别 |

## 与定位链的关系

`A11Y-LABEL-01` 和 `A11Y-NAME-01` 不只是体验问题，**它们直接决定你能否用 `role+name` 定位**。
所以修可访问性 = 让测试更稳定，这两件事是同一个投入。

反过来：如果某个元素只能靠坐标点，通常是它缺少可访问名称。`ott locator` 的降级记录会暴露这一点。

## 用法

```bash
ott a11y --demo                    # 内置反面示例，6 条规则全部命中
ott a11y --file page.html          # 检查本地页面
ott a11y --file page.html --json   # 机器可读
ott a11y --file page.html --strict # 有 high 级问题则非零退出（CI 门禁）
```

示例输出：

```
[high] A11Y-LABEL-01 3 个表单控件缺少可访问名称
    详情：控件无法被读屏正确识别，也无法被 role+name 定位
    修复：使用 <label for> 或 aria-label
    参考：WCAG 3.3.2, WCAG 4.1.2
```

## 什么样的写法算通过

```html
<html lang="zh-CN">
  <img alt="订单趋势图" src="chart.png">
  <label for="q">搜索</label><input id="q">
  <button aria-label="关闭">×</button>
  <div role="button" tabindex="0">提交</div>
</html>
```

## 不覆盖

- 静态模式不覆盖：颜色对比度、焦点顺序、ARIA live region。
- 浏览器模式覆盖对比度与 `tabindex`/`aria-hidden` 问题；完整的 axe-core 规则需要显式提供脚本。

这些在 v0.6 用真实浏览器 + axe-core 补齐。当前版本的结论只对上述 6 条负责，
报告里也会写明这一点。

---

## 浏览器模式

```bash
ott a11y --url http://127.0.0.1:8080/a11y
```

内置四项检查（不需要任何外部脚本）：

| ID | 检查 | 方法 |
|---|---|---|
| `A11Y-CONTRAST-01` | 文字对比度 | 读计算样式的前景/背景，按 WCAG 相对亮度算比值 |
| `A11Y-TABINDEX-01` | 正数 tabindex | 打乱自然焦点顺序 |
| `A11Y-ARIAHIDDEN-01` | aria-hidden 内仍可聚焦 | 隐藏但对键盘仍可达 |

### 启用完整 axe-core

```bash
export ONETRUTH_AXE_PATH=/path/to/axe.min.js
ott a11y --url http://127.0.0.1:8080/a11y
```

加载后会把 axe 的 violations 一并纳入，ID 前缀为 `AXE-`，严重度映射：
`critical/serious → high`、`moderate → medium`、`minor → low`。

**不联网下载 axe**：脚本必须由使用者提供路径。理由和项目其他部分一致——运行时不要偷偷访问网络。

实测（本机示例页，加载 axe-core 4.10.2）：

```
内置 A11Y-CONTRAST-01  对比度 1.54:1，要求 4.5:1
内置 A11Y-ARIAHIDDEN-01
AXE-button-name / AXE-color-contrast / AXE-html-has-lang / AXE-image-alt
AXE-label / AXE-link-name / AXE-select-name …
共 13 项（8 项来自 axe）
```
