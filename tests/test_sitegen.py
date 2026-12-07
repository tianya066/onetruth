"""Static site generator tests: the renderer and the built output."""

from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

from onetruth import sitegen

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


class MarkdownTest(unittest.TestCase):
    def test_heading_gets_id(self):
        html, heads = sitegen.render_markdown("## 快速开始")
        self.assertIn('id="快速开始"', html)
        self.assertEqual(heads[0][0], 2)

    def test_table_renders_with_alignment(self):
        md = "| 名称 | 数量 |\n|---|---:|\n| a | 1 |"
        html, _ = sitegen.render_markdown(md)
        self.assertIn("<table>", html)
        self.assertIn("text-align:right", html)
        self.assertIn("<td", html)

    def test_code_fence_is_escaped(self):
        html, _ = sitegen.render_markdown("```bash\necho '<hi>'\n```")
        self.assertIn("<pre><code", html)
        self.assertIn("&lt;hi&gt;", html)
        self.assertNotIn("<hi>", html)

    def test_inline_code_and_bold(self):
        html, _ = sitegen.render_markdown("这是 **重点** 和 `code`")
        self.assertIn("<strong>重点</strong>", html)
        self.assertIn("<code>code</code>", html)

    def test_image_renders_before_link(self):
        html, _ = sitegen.render_markdown("![架构](assets/a.svg)")
        self.assertIn('<img src="assets/a.svg" alt="架构"', html)
        self.assertNotIn("!&#x5B;", html)

    def test_ordered_and_unordered_lists(self):
        html, _ = sitegen.render_markdown("- a\n- b\n\n1. x\n2. y")
        self.assertIn("<ul>", html)
        self.assertIn("<ol>", html)

    def test_external_link_opens_new_tab(self):
        html, _ = sitegen.render_markdown("[GH](https://github.com)")
        self.assertIn('target="_blank"', html)
        self.assertIn('rel="noopener"', html)

    def test_no_raw_html_injection(self):
        html, _ = sitegen.render_markdown('<script>alert(1)</script>')
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_blockquote(self):
        html, _ = sitegen.render_markdown("> 引用一行")
        self.assertIn("<blockquote>", html)


class BuildTest(unittest.TestCase):
    def test_builds_all_configured_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            written = sitegen.build(DOCS, out)
            self.assertGreaterEqual(len(written), 10)
            for path in written:
                self.assertTrue(path.is_file())
                text = path.read_text(encoding="utf-8")
                self.assertIn("<main>", text)
                self.assertIn("</html>", text)

    def test_assets_are_copied(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            sitegen.build(DOCS, out)
            self.assertTrue((out / "assets" / "architecture.svg").is_file())
            self.assertTrue((out / "assets" / "logo.svg").is_file())

    def test_internal_links_resolve(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            sitegen.build(DOCS, out)
            missing: list[str] = []
            for page in out.glob("*.html"):
                text = page.read_text(encoding="utf-8")
                for href in re.findall(r'href="([^"#:]+\.html)"', text):
                    if not (out / href).is_file():
                        missing.append(f"{page.name} -> {href}")
            self.assertEqual(missing, [], missing)

    def test_every_page_has_the_site_title(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            sitegen.build(DOCS, out)
            for page in out.glob("*.html"):
                self.assertIn("ONE TRUTH", page.read_text(encoding="utf-8"), page.name)


if __name__ == "__main__":
    unittest.main()
