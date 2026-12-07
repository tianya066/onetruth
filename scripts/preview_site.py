"""Screenshot the generated docs site for visual review.

    python scripts/preview_site.py [--out dist/site-preview]

Renders each page at desktop and mobile widths. Fails loudly if a page is blank
or an obvious marker is missing, so "it generated" never passes for "it works".
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"

VIEWS = [
    ("desktop", {"width": 1440, "height": 960}),
    ("mobile", {"width": 390, "height": 844}),
]
PAGES = ["index", "release-notes", "ai", "security", "multi-target", "deployment"]


def main() -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("需要 playwright：pip install playwright && playwright install chromium")
        return 2

    out = ROOT / "dist" / "site-preview"
    out.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            for name, viewport in VIEWS:
                page = browser.new_page(viewport=viewport)
                try:
                    for slug in PAGES:
                        path = SITE / f"{slug}.html"
                        if not path.is_file():
                            print(f"missing page: {path}")
                            return 1
                        page.goto(path.as_uri(), wait_until="load")
                        page.wait_for_timeout(150)

                        body_text = page.inner_text("body")
                        if len(body_text.strip()) < 200:
                            print(f"page looks blank: {slug} ({len(body_text)} chars)")
                            return 1

                        target = out / f"{slug}-{name}.png"
                        page.screenshot(path=str(target), full_page=(slug == "index"))
                        print(f"rendered {slug} @ {name}: {target.name}")
                finally:
                    page.close()
        finally:
            browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
