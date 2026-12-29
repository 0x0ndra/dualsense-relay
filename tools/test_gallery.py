import hashlib
import io
import subprocess
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urlparse

import gallery


class GalleryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cache = self.root / "gallery"
        self.cache.mkdir()
        self.public = self.root / "panel" / "public"
        self.png = (gallery.PANEL / "public" / "edition-resident.png").read_bytes()
        self.spec = dict(
            url="https://example.org/white", sha256=hashlib.sha256(self.png).hexdigest()
        )

    def stage(self):
        subprocess.run(
            [
                "bash",
                gallery.PANEL / "install-assets.sh",
                self.root,
                self.public.parent,
            ],
            check=True,
        )

    def test_source_archive_has_every_design_without_network(self):
        self.stage()
        self.assertEqual(len(gallery.CATALOG), 32)
        self.assertIn("white", gallery.CATALOG)
        for key, spec in gallery.CATALOG.items():
            self.assertRegex(key, r"^[a-z0-9-]{1,36}$")
            if spec:
                url = urlparse(spec["url"])
                self.assertEqual(url.scheme, "https")
                self.assertIn(
                    url.netloc,
                    {"gmedia.playstation.com", "media.direct.playstation.com"},
                )
                self.assertRegex(spec["sha256"], r"^[a-f0-9]{64}$")
            else:
                self.assertTrue(
                    (self.public / gallery.filename(key))
                    .read_bytes()
                    .startswith(b"\x89PNG\r\n\x1a\n")
                )
        for name in [
            "gallery.json",
            "public/illustrations.js",
            "public/controller.svg",
            "public/editions.js",
        ]:
            self.assertTrue((self.public.parent / name).is_file())
        self.assertIn("/controller.svg", (self.public / "index.html").read_text())

    def test_fetch_pinned_image_once_and_recheck_before_install(self):
        self.stage()
        with (
            patch.object(gallery, "CATALOG", {"white": self.spec}),
            patch.object(
                gallery, "urlopen", return_value=io.BytesIO(self.png)
            ) as fetch,
        ):
            self.assertTrue(gallery.fetch(self.cache, "white"))
            self.assertTrue(gallery.fetch(self.cache, "white"))
            fetch.assert_called_once()
            gallery.install(self.cache, self.public)
            for name in ["index.html", "map.css"]:
                self.assertIn("/dualsense.png", (self.public / name).read_text())
            (self.cache / "dualsense.png").write_bytes(b"damaged")
            gallery.install(self.cache, self.public)
            self.assertEqual((self.public / "dualsense.png").read_bytes(), self.png)

    def test_bad_image_or_timeout_only_affects_one_design(self):
        with (
            patch.object(
                gallery, "urlopen", side_effect=[io.BytesIO(b"wrong"), TimeoutError()]
            ),
            redirect_stderr(io.StringIO()),
        ):
            self.assertFalse(gallery.fetch(self.cache, "gtawhite"))
            self.assertFalse(gallery.fetch(self.cache, "edge"))
        self.assertEqual(list(self.cache.iterdir()), [])
