import io
import os
import tempfile
import unittest
from pathlib import Path

import yaml
from PIL import Image

import capture

ROOT = Path(__file__).resolve().parent.parent


def png(noise=True):
    size = (1080, 600)
    img = Image.frombytes("RGB", size, os.urandom(size[0] * size[1] * 3)) if noise else Image.new("RGB", size, "white")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


class CaptureTest(unittest.TestCase):
    def test_every_profile_screenshot_has_a_recipe_and_vice_versa(self):
        projects = yaml.safe_load((ROOT / "projects.yml").read_text())["projects"]
        used = [s["src"].removeprefix("assets/") for p in projects for s in p.get("screenshots", [])]
        self.assertCountEqual(used, [s["file"] for s in capture.load()])

    def test_snapshots_come_from_the_address_the_card_links_to(self):
        projects = yaml.safe_load((ROOT / "projects.yml").read_text())["projects"]
        urls = {s["file"]: s["url"] for s in capture.load()}
        for p in projects:
            for s in p.get("screenshots", []):
                self.assertTrue(urls[s["src"].removeprefix("assets/")].startswith(p.get("live", "missing")), p["slug"])

    def test_recipes_are_complete(self):
        for s in capture.load():
            self.assertTrue(s["url"].startswith("https://"), s)
            self.assertTrue(s["expect"], s)

    def test_webp_is_card_sized_and_under_the_limit(self):
        data = capture.to_webp(png())
        self.assertLessEqual(len(data), capture.MAX_BYTES)
        self.assertEqual(Image.open(io.BytesIO(data)).size, (540, 300))

    def test_failed_or_blank_shot_keeps_the_old_image(self):
        def down(_):
            raise ValueError("HTTP 503")

        with tempfile.TemporaryDirectory() as d:
            old = Path(d, "a.webp")
            old.write_bytes(b"old")
            for camera in (down, lambda _: png(noise=False)):
                self.assertIn("a.webp", capture.capture({"file": "a.webp"}, d, camera))
                self.assertEqual(old.read_bytes(), b"old")
            self.assertIsNone(capture.capture({"file": "a.webp"}, d, lambda _: png()))
            self.assertNotEqual(old.read_bytes(), b"old")


if __name__ == "__main__":
    unittest.main()
