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
