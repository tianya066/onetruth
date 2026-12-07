"""Build the static documentation site. Used locally and by GitHub Pages.

    python scripts/build_site.py [--out site]
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from onetruth.sitegen import build  # noqa: E402


def main() -> int:
    out = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else ROOT / "site"
    written = build(ROOT / "docs", out)
    print(f"built {len(written)} pages -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
