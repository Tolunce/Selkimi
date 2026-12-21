"""Offline tests for local appearance preferences and avatar uploads."""
import base64
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = tempfile.TemporaryDirectory(prefix="Selkimi-appearance-test-")
os.environ["LOCALAPPDATA"] = _TMP.name
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import appearance  # noqa: E402
import jobs  # noqa: E402

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


class AppearanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="Selkimi-appearance-store-")
        self.old = (appearance.FILE, appearance.AVATAR_DIR)
        appearance.FILE = Path(self.tmp.name) / "appearance.json"
        appearance.AVATAR_DIR = Path(self.tmp.name) / "avatars"

    def tearDown(self):
        appearance.FILE, appearance.AVATAR_DIR = self.old
        self.tmp.cleanup()

    def test_global_default_is_the_modern_theme(self):
        self.assertEqual(appearance.load(), {"version": 1, "theme": "modern", "avatars": {}})
        self.assertEqual(jobs.state("")["appearance"]["theme"], "modern")

    def test_theme_and_dicebear_round_trip(self):
        saved = appearance.save({"theme": "classic", "avatars": {
            "GPT": {"kind": "dicebear", "style": "lorelei", "seed": "  龙妈  ", "background": "#E2ECE5"},
            "DS": {"kind": "dicebear", "style": "funEmoji", "seed": "", "background": ""},
            "unknown": {"kind": "dicebear", "style": "lorelei", "seed": "x"},
        }})
        self.assertEqual(saved["theme"], "classic")
        self.assertEqual(saved["avatars"]["GPT"], {"kind": "dicebear", "style": "lorelei",
                                                   "seed": "龙妈", "background": "e2ece5"})
        self.assertEqual(saved["avatars"]["DS"]["seed"], "DS")
        self.assertEqual(saved["avatars"]["DS"]["background"], "")
        self.assertNotIn("unknown", saved["avatars"])
        self.assertEqual(appearance.load(), saved)
        with self.assertRaises(ValueError):
            appearance.save({"theme": "neon", "avatars": {}})
        with self.assertRaises(ValueError):
            appearance.save({"theme": "modern", "avatars": {"GPT": {"kind": "dicebear", "style": "nope"}}})
        with self.assertRaises(ValueError):
            appearance.save({"theme": "modern", "avatars": {"GPT": {"kind": "dicebear", "style": "initials", "background": "bad"}}})

    def test_upload_is_validated_saved_and_replaced(self):
        data_url = "data:image/png;base64," + base64.b64encode(PNG_1X1).decode()
        saved = appearance.save({"theme": "modern", "avatars": {"DS": {"kind": "image", "dataUrl": data_url}}})
        item = saved["avatars"]["DS"]
        self.assertEqual(item["kind"], "image")
        self.assertNotIn("dataUrl", item)
        first = appearance.AVATAR_DIR / item["file"]
        self.assertTrue(first.is_file())
        self.assertEqual(first.read_bytes(), PNG_1X1)
        self.assertEqual(appearance.load()["avatars"]["DS"], item)

        again = appearance.save({"theme": "modern", "avatars": {"DS": {"kind": "image", "dataUrl": data_url}}})
        second = appearance.AVATAR_DIR / again["avatars"]["DS"]["file"]
        self.assertTrue(second.is_file())
        self.assertFalse(first.exists())
        with self.assertRaises(ValueError):
            appearance.save({"theme": "modern", "avatars": {"DS": {"kind": "image", "dataUrl": "data:text/plain;base64,AAAA"}}})
        with self.assertRaises(ValueError):
            appearance.save({"theme": "modern", "avatars": {"DS": {"kind": "image",
                "dataUrl": "data:image/png;base64," + base64.b64encode(b"not really a png file").decode()}}})
        with self.assertRaises(ValueError):
            appearance.save({"theme": "modern", "avatars": {"DS": {"kind": "image", "file": "../appearance.json"}}})

    def test_damaged_file_falls_back_safely(self):
        appearance.FILE.write_text("{not json", encoding="utf-8")
        self.assertEqual(appearance.load()["theme"], "modern")
        appearance.FILE.write_text(json.dumps({"theme": "classic", "avatars": {
            "GPT": {"kind": "dicebear", "style": "shapes", "seed": "龙", "background": "FFFFFF"},
            "DS": {"kind": "image", "file": "../outside.png"},
        }}), encoding="utf-8")
        got = appearance.load()
        self.assertEqual(got["theme"], "classic")
        self.assertEqual(got["avatars"], {"GPT": {"kind": "dicebear", "style": "shapes",
                                                  "seed": "龙", "background": "ffffff"}})


if __name__ == "__main__":
    unittest.main(verbosity=2)
