"""Lightweight contract checks for the static panel."""

import re
import unittest
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = {}
        self.paths = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "id" in values:
            key = values["id"]
            if key in self.ids:
                raise ValueError(f"Duplicate element id: {key}")
            self.ids[key] = tag
        for key in ("src", "href"):
            if key in values:
                self.paths.append(values[key])


class Assets(unittest.TestCase):
    def test_panel(self):
        public = Path(__file__).parent / "public"
        page = Page()
        page.feed((public / "index.html").read_text())
        self.assertEqual(page.ids["settings-form"], "form")
        for path in page.paths:
            if path.startswith("#"):
                self.assertIn(path[1:], page.ids)
            else:
                self.assertTrue(
                    path.startswith("/") and (public / path[1:]).is_file(), path
                )
        for key in re.findall(r'\$\("([\w-]+)"\)', (public / "app.js").read_text()):
            self.assertIn(key, page.ids)
        for asset in public.glob("*.svg"):
            ElementTree.parse(asset)

    def test_map(self):
        public = Path(__file__).parent / "public"
        page = Page()
        page.feed((public / "index.html").read_text())
        self.assertEqual(page.ids["map"], "section")
        for path in ("#map", "/map.js", "/map.css"):
            self.assertIn(path, page.paths)
        css = (public / "map.css").read_text()
        for asset in ("controller.svg", "pro-pad.svg"):
            self.assertIn("/" + asset, css)
            self.assertTrue((public / asset).is_file())
        script = (public / "map.js").read_text()
        for key, source, target in [
            ("circle", "○", "A"),
            ("cross", "×", "B"),
            ("square", "□", "Y"),
            ("triangle", "△", "X"),
            ("ps", "PS", "HOME"),
            ("touch", "Touchpad", "Capture"),
            ("options", "Options", "+"),
            ("create", "Create", "−"),
            ("l1", "L1", "L"),
            ("r1", "R1", "R"),
            ("l2", "L2", "ZL"),
            ("r2", "R2", "ZR"),
        ]:
            with self.subTest(key=key):
                row = r",\s*".join(
                    re.escape(f'"{item}"') for item in (key, source, target)
                )
                self.assertRegex(script, r"\[\s*" + row)
