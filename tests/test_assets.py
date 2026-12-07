"""Validate that the SVG assets are well-formed XML (no browser needed)."""

from __future__ import annotations

import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "docs" / "assets"


class SvgAssetsTest(unittest.TestCase):
    def test_assets_exist(self):
        for name in ("logo.svg", "architecture.svg"):
            self.assertTrue((ASSETS / name).is_file(), name)

    def test_assets_are_well_formed_xml(self):
        for path in sorted(ASSETS.glob("*.svg")):
            with self.subTest(path.name):
                ET.fromstring(path.read_text(encoding="utf-8"))

    def test_logo_has_accessible_title(self):
        text = (ASSETS / "logo.svg").read_text(encoding="utf-8")
        self.assertIn("<title>", text)
        self.assertIn('aria-label', text)


if __name__ == "__main__":
    unittest.main()
