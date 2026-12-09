"""Static documentation site generator.

Zero dependencies: the Markdown subset used by this project's docs is rendered
by the code below, so `ott site` works on a machine with nothing installed but
Python. The subset is deliberate: headings, paragraphs, lists, tables, fenced
code, blockquotes, inline code/links/bold, horizontal rules.

Anything outside that subset is passed through as escaped text rather than
silently mangled - a docs site that misrenders is worse than one that omits.
"""

from __future__ import annotations

import html
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

SITE_TITLE = "ONE TRUTH"
SITE_TAGLINE = "不接受没有证据的通过。"
SITE_REPO = "https://github.com/tianya066/onetruth"

# (source file, slug, nav title, group)
PAGES = [
    ("INDEX.md", "index", "首页", "开始"),
    ("RELEASE_NOTES.md", "release-notes", "版本说明", "开始"),
    ("DEPLOYMENT.md", "deployment", "安装与部署", "开始"),
    ("PRD.md", "prd", "产品定义", "设计"),
    ("ADR.md", "adr", "架构决策", "设计"),
    ("DATA_MODEL.md", "data-model", "数据模型", "设计"),
    ("MULTI_TARGET.md", "multi-target", "多端适配", "能力"),
    ("APP_TESTING.md", "app-testing", "UI 与 APP 测试", "能力"),
    ("UNIFIED_CASES.md", "unified-cases", "统一用例", "能力"),
    ("CHAINS.md", "chains", "跨端串联", "能力"),
    ("MINIPROGRAM.md", "miniprogram", "微信小程序", "能力"),
    ("PERFORMANCE.md", "performance", "性能测试", "能力"),
    ("SECURITY_TESTING.md", "security", "安全测试", "能力"),
    ("DB_ASSERTIONS.md", "db", "数据库断言", "能力"),
    ("ACCESSIBILITY.md", "a11y", "可访问性", "能力"),
    ("AI_CAPABILITIES.md", "ai", "AI 能力", "能力"),
    ("VERSIONING.md", "versioning", "版本与发布", "维护"),
    ("RUNS.md", "runs", "并发与对比", "维护"),
    ("TEAM_SERVER.md", "team-server", "团队报告服务", "维护"),
    ("CI_TEMPLATES.md", "ci-templates", "CI 集成模板", "维护"),
]

GROUPS = ("开始", "设计", "能力", "维护")

SLUG_STRIP = re.compile(r"[^\w\u4e00-\u9fff-]+")

# Docs link to each other with `.md` names (so they work on GitHub). The site
# rewrites those to the generated `.html` pages; anything outside docs/ points
# back at the repository instead of becoming a dead link.
LINK_MAP = {filename: f"{slug}.html" for filename, slug, _title, _group in PAGES}


def slugify(text: str) -> str:
    text = text.strip().lower()
    text = SLUG_STRIP.sub("-", text.replace(" ", "-"))
    return text.strip("-") or "section"


def _inline(text: str) -> str:
    """Escape, then apply inline markdown with code spans protected."""
    codes: list[str] = []

    def stash(match: re.Match) -> str:
        codes.append(match.group(1))
        return f"\x00CODE{len(codes) - 1}\x00"

    text = re.sub(r"`([^`]+)`", stash, text)
    text = html.escape(text, quote=False)

    # images first: otherwise the link rule below would eat the [alt](src) part
    def image(match: re.Match) -> str:
        alt, src = match.group(1), match.group(2)
        return f'<img src="{src}" alt="{alt}" loading="lazy">'

    text = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", image, text)

    # links [label](url)
    def link(match: re.Match) -> str:
        label, url = match.group(1), match.group(2)
        base, _, anchor = url.partition("#")
        if base in LINK_MAP:
            url = LINK_MAP[base] + (f"#{anchor}" if anchor else "")
        elif base.startswith("../"):
            url = f"{SITE_REPO}/blob/main/{base[3:]}" + (f"#{anchor}" if anchor else "")
        external = url.startswith(("http://", "https://"))
        attrs = ' target="_blank" rel="noopener"' if external else ""
        return f'<a href="{url}"{attrs}>{label}</a>'

    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", text)

    def unstash(match: re.Match) -> str:
        return f"<code>{html.escape(codes[int(match.group(1))], quote=False)}</code>"

    return re.sub(r"\x00CODE(\d+)\x00", unstash, text)


def _table_row(line: str) -> list[str]:
    cells = line.strip().strip("|").split("|")
    return [cell.strip() for cell in cells]


def _is_separator(line: str) -> bool:
    cells = _table_row(line)
    return bool(cells) and all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells)


def render_markdown(text: str) -> tuple[str, list[tuple[int, str, str]]]:
    """Return (html, headings) where headings are (level, slug, text)."""
    lines = text.splitlines()
    out: list[str] = []
    headings: list[tuple[int, str, str]] = []
    index = 0

    while index < len(lines):
        line = lines[index]
        stripped = line.strip()

        # fenced code
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            index += 1
            body: list[str] = []
            while index < len(lines) and not lines[index].strip().startswith("```"):
                body.append(lines[index])
                index += 1
            index += 1  # skip closing fence
            cls = f' class="language-{html.escape(lang)}"' if lang else ""
            out.append(f"<pre><code{cls}>{html.escape(chr(10).join(body), quote=False)}</code></pre>")
            continue

        # heading
        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        if heading:
            level = len(heading.group(1))
            label = heading.group(2).strip()
            slug = slugify(label)
            headings.append((level, slug, label))
            out.append(f'<h{level} id="{slug}">{_inline(label)}</h{level}>')
            index += 1
            continue

        # table: header line + separator
        if stripped.startswith("|") and index + 1 < len(lines) and _is_separator(lines[index + 1]):
            header = _table_row(stripped)
            aligns = []
            for cell in _table_row(lines[index + 1]):
                if cell.startswith(":") and cell.endswith(":"):
                    aligns.append("center")
                elif cell.endswith(":"):
                    aligns.append("right")
                else:
                    aligns.append("left")
            index += 2
            body_rows: list[list[str]] = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                body_rows.append(_table_row(lines[index]))
                index += 1

            out.append('<div class="tablewrap"><table><thead><tr>')
            for i, cell in enumerate(header):
                align = aligns[i] if i < len(aligns) else "left"
                out.append(f'<th style="text-align:{align}">{_inline(cell)}</th>')
            out.append("</tr></thead><tbody>")
            for row in body_rows:
                out.append("<tr>")
                for i, cell in enumerate(row):
                    align = aligns[i] if i < len(aligns) else "left"
                    out.append(f'<td style="text-align:{align}">{_inline(cell)}</td>')
                out.append("</tr>")
            out.append("</tbody></table></div>")
            continue

        # horizontal rule
        if re.fullmatch(r"-{3,}|\*{3,}", stripped):
            out.append("<hr>")
            index += 1
            continue

        # blockquote
        if stripped.startswith(">"):
            body = []
            while index < len(lines) and lines[index].strip().startswith(">"):
                body.append(lines[index].strip().lstrip(">").strip())
                index += 1
            out.append(f"<blockquote><p>{_inline(' '.join(body))}</p></blockquote>")
            continue

        # lists
        if re.match(r"^[-*+]\s+", stripped) or re.match(r"^\d+\.\s+", stripped):
            ordered = bool(re.match(r"^\d+\.\s+", stripped))
            items: list[str] = []
            while index < len(lines):
                current = lines[index].strip()
                pattern = r"^\d+\.\s+(.*)$" if ordered else r"^[-*+]\s+(.*)$"
                match = re.match(pattern, current)
                if not match:
                    break
                items.append(match.group(1))
                index += 1
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{_inline(i)}</li>" for i in items) + f"</{tag}>")
            continue

        # blank
        if not stripped:
            index += 1
            continue

        # paragraph: consume until blank or a block starter
        para = [stripped]
        index += 1
        while index < len(lines):
            nxt = lines[index].strip()
            if not nxt:
                break
            if (nxt.startswith(("#", "```", ">", "|"))
                    or re.fullmatch(r"-{3,}", nxt)
                    or re.match(r"^[-*+]\s+", nxt)
                    or re.match(r"^\d+\.\s+", nxt)):
                break
            para.append(nxt)
            index += 1
        out.append(f"<p>{_inline(' '.join(para))}</p>")

    return "\n".join(out), headings


CSS = """
:root{
  --bg:#ffffff;--bg-soft:#f8fafc;--ink:#0f172a;--ink-2:#475569;--ink-3:#94a3b8;
  --line:#e2e8f0;--accent:#0891b2;--accent-soft:#ecfeff;--code:#0f172a;
  --radius:10px;--max:1180px;
}
@media (prefers-color-scheme:dark){
  :root{--bg:#0b1220;--bg-soft:#111a2b;--ink:#e2e8f0;--ink-2:#a8b6cc;--ink-3:#64748b;
  --line:#1e293b;--accent:#22d3ee;--accent-soft:#082f38;--code:#0b1220;}
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);
  font:16px/1.75 ui-sans-serif,system-ui,-apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;
  -webkit-font-smoothing:antialiased}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
code{background:var(--bg-soft);border:1px solid var(--line);border-radius:5px;
  padding:1px 5px;font-size:.9em;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
pre{background:var(--code);color:#e2e8f0;border-radius:var(--radius);padding:16px 18px;
  overflow:auto;border:1px solid var(--line)}
pre code{background:none;border:none;padding:0;color:inherit;font-size:.88em}
header.top{position:sticky;top:0;z-index:20;background:color-mix(in srgb,var(--bg) 88%,transparent);
  backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
.top-in{max-width:var(--max);margin:0 auto;padding:12px 24px;display:flex;align-items:center;gap:14px}
.brand{display:flex;align-items:center;gap:10px;font-weight:700;color:var(--ink);letter-spacing:.02em}
.brand svg{width:28px;height:28px;color:var(--accent)}
.brand small{font-weight:500;color:var(--ink-3);letter-spacing:.08em}
.top nav{margin-left:auto;display:flex;gap:18px;font-size:14px}
.top nav a{color:var(--ink-2)}
.search{margin-left:18px}
.search input{width:190px;padding:7px 12px;border-radius:8px;border:1px solid var(--line);
  background:var(--bg-soft);color:var(--ink);font-size:13px;outline:none}
.search input:focus{border-color:var(--accent)}
.layout{max-width:var(--max);margin:0 auto;display:grid;grid-template-columns:230px minmax(0,1fr);gap:40px;padding:32px 24px 80px}
aside.side{position:sticky;top:74px;align-self:start;max-height:calc(100vh - 100px);overflow:auto}
.side h4{margin:22px 0 8px;font-size:11px;letter-spacing:.12em;color:var(--ink-3);text-transform:uppercase}
.side h4:first-child{margin-top:0}
.side a{display:block;padding:5px 10px;border-radius:7px;color:var(--ink-2);font-size:14px}
.side a:hover{background:var(--bg-soft);text-decoration:none}
.side a.active{background:var(--accent-soft);color:var(--accent);font-weight:600}
main{min-width:0;overflow-wrap:break-word}
main h1{font-size:34px;line-height:1.25;margin:0 0 18px;letter-spacing:-.01em}
main h2{font-size:23px;margin:38px 0 14px;padding-top:8px;border-top:1px solid var(--line)}
main h3{font-size:17px;margin:26px 0 10px}
main p{margin:12px 0;color:var(--ink-2)}
main li{color:var(--ink-2);margin:6px 0}
main strong{color:var(--ink)}
main img{max-width:100%;height:auto;display:block;margin:20px auto;
  border-radius:var(--radius);border:1px solid var(--line);background:#fff;padding:8px}
.tablewrap{overflow-x:auto;margin:18px 0;-webkit-overflow-scrolling:touch}
table{width:100%;border-collapse:collapse;font-size:14px;min-width:460px}
th,td{border:1px solid var(--line);padding:9px 12px;vertical-align:top}
td code,th code{white-space:nowrap}
th{background:var(--bg-soft);font-weight:600;color:var(--ink)}
td{color:var(--ink-2)}
blockquote{margin:18px 0;padding:10px 16px;border-left:3px solid var(--accent);
  background:var(--accent-soft);border-radius:0 8px 8px 0;color:var(--ink-2)}
blockquote p{margin:0}
hr{border:none;border-top:1px solid var(--line);margin:34px 0}
.toc{margin:0 0 26px;padding:14px 18px;background:var(--bg-soft);border:1px solid var(--line);border-radius:var(--radius)}
.toc strong{display:block;font-size:12px;letter-spacing:.1em;color:var(--ink-3);margin-bottom:8px}
.toc a{display:block;font-size:14px;padding:3px 0;color:var(--ink-2)}
.toc a.l3{padding-left:14px;font-size:13px}
footer{border-top:1px solid var(--line);margin-top:40px;padding:26px 24px 60px;
  text-align:center;color:var(--ink-3);font-size:13px}
footer a{color:var(--ink-2)}
.pager{display:flex;justify-content:space-between;gap:16px;margin-top:44px;padding-top:20px;border-top:1px solid var(--line);font-size:14px}
.pager a{display:block;max-width:48%}
.pager .next{text-align:right;margin-left:auto}
@media (max-width:900px){
  .layout{grid-template-columns:1fr;gap:18px}
  aside.side{position:static;max-height:210px;overflow:auto;
    border-bottom:1px solid var(--line);padding-bottom:14px}
  .top nav{display:none}
  .search input{width:130px}
  main h1{font-size:27px}
  table{font-size:13px}
}
"""


LOGO = """<svg viewBox="0 0 128 128" aria-hidden="true"><circle cx="64" cy="58" r="38"
fill="none" stroke="currentColor" stroke-width="8"/><path d="M45 58 L58 71 L84 44" fill="none"
stroke="currentColor" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>
<line x1="38" y1="106" x2="90" y2="106" stroke="currentColor" stroke-width="8" stroke-linecap="round"/></svg>"""


def _page_html(title: str, body: str, toc: str, prev_link: str, next_link: str,
               nav: str, depth: int) -> str:
    # Put the in-page TOC *after* the H1: a table of contents above the title
    # reads like the page starts in the middle.
    if toc:
        match = re.search(r"</h1>", body)
        if match:
            body = body[: match.end()] + toc + body[match.end():]
        else:
            body = toc + body
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} · {SITE_TITLE}</title>
<meta name="description" content="{html.escape(SITE_TAGLINE)}">
<style>{CSS}</style>
</head>
<body>
<header class="top"><div class="top-in">
  <a class="brand" href="{'index.html' if depth == 0 else '../index.html'}">
    {LOGO}<span>{SITE_TITLE} <small>OTT</small></span>
  </a>
  <nav>
    <a href="{'index.html' if depth == 0 else '../index.html'}">首页</a>
    <a href="{'release-notes.html' if depth == 0 else '../release-notes.html'}">版本说明</a>
    <a href="{'deployment.html' if depth == 0 else '../deployment.html'}">安装</a>
    <a href="{SITE_REPO}" target="_blank" rel="noopener">GitHub</a>
  </nav>
  <div class="search"><input id="q" type="search" placeholder="搜索文档…" autocomplete="off"></div>
</div></header>
<div class="layout">
  <aside class="side">{nav}</aside>
  <main>
    {body}
    <div class="pager">{prev_link}{next_link}</div>
  </main>
</div>
<footer>
  <p><strong>{SITE_TITLE}</strong> · {html.escape(SITE_TAGLINE)}</p>
  <p><a href="{SITE_REPO}">GitHub</a> · <a href="{SITE_REPO}/blob/main/LICENSE">MIT</a></p>
</footer>
<script>
(function(){{
  var input=document.getElementById('q');
  input.addEventListener('input',function(){{
    var v=input.value.trim().toLowerCase();
    Array.prototype.forEach.call(document.querySelectorAll('.navgroup'),function(g){{
      var any=false;
      Array.prototype.forEach.call(g.querySelectorAll('a'),function(a){{
        var hit=!v||a.textContent.toLowerCase().indexOf(v)>-1;
        a.style.display=hit?'':'none';
        if(hit)any=true;
      }});
      g.style.display=any?'':'none';
    }});
  }});
}})();
</script>
</body>
</html>
"""


@dataclass
class Page:
    slug: str
    title: str
    group: str
    html: str
    headings: list[tuple[int, str, str]]


def build(docs_dir: Path, out_dir: Path) -> list[Path]:
    pages: list[Page] = []
    for filename, slug, nav_title, group in PAGES:
        path = docs_dir / filename
        if not path.is_file():
            continue
        body, headings = render_markdown(path.read_text(encoding="utf-8"))
        pages.append(Page(slug, nav_title, group, body, headings))

    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    # Assets referenced by the docs (architecture.svg, logo.svg) must travel with
    # the pages, otherwise the site renders with broken images.
    assets_src = docs_dir / "assets"
    if assets_src.is_dir():
        assets_dst = out_dir / "assets"
        if assets_dst.exists():
            shutil.rmtree(assets_dst)
        shutil.copytree(assets_src, assets_dst)

    for i, page in enumerate(pages):
        nav_parts = []
        for group in GROUPS:
            group_pages = [p for p in pages if p.group == group]
            if not group_pages:
                continue
            nav_parts.append(f'<div class="navgroup"><h4>{group}</h4>')
            for p in group_pages:
                cls = ' class="active"' if p.slug == page.slug else ""
                nav_parts.append(f'<a{cls} href="{p.slug}.html">{p.title}</a>')
            nav_parts.append("</div>")
        nav = "".join(nav_parts)

        toc = ""
        h2s = [(lvl, slug, text) for lvl, slug, text in page.headings if lvl in (2, 3)]
        if len(h2s) >= 2:
            items = "".join(
                f'<a class="l{lvl}" href="#{slug}">{html.escape(text)}</a>' for lvl, slug, text in h2s
            )
            toc = f'<div class="toc"><strong>本页目录</strong>{items}</div>'

        prev_link = next_link = ""
        if i > 0:
            prev = pages[i - 1]
            prev_link = f'<a href="{prev.slug}.html">← {prev.title}</a>'
        if i + 1 < len(pages):
            nxt = pages[i + 1]
            next_link = f'<a class="next" href="{nxt.slug}.html">{nxt.title} →</a>'

        target = out_dir / f"{page.slug}.html"
        target.write_text(
            _page_html(page.title, page.html, toc, prev_link, next_link, nav, 0),
            encoding="utf-8",
        )
        written.append(target)

    return written
