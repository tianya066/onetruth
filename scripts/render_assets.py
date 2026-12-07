"""Render the SVG assets to PNG for visual review.

Kept as a script (not part of CI) because it needs a browser. Run:
    python scripts/render_assets.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist" / "assets-preview"


def main() -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("需要 playwright：pip install playwright && playwright install chromium")
        return 2

    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 900, "height": 480})
        try:
            for name in ("logo.svg", "architecture.svg"):
                svg = (ROOT / "docs" / "assets" / name).resolve()
                # Navigate to the SVG directly: an <img src="file://..."> inside an
                # about:blank page is blocked and renders as a broken image.
                page.goto(svg.as_uri(), wait_until="load")
                page.wait_for_timeout(200)
                target = OUT / name.replace(".svg", ".png")
                page.screenshot(path=str(target))
                print(f"rendered: {target}")
        finally:
            browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
