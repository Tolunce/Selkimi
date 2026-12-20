import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="Selkimi-lang-test-")
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import language_pref  # noqa: E402


class LanguagePreferenceTests(unittest.TestCase):
    def test_defaults_and_persistent_round_trip(self):
        self.assertEqual(language_pref.get(), {"ui": "zh", "reply": "auto"})
        self.assertEqual(language_pref.directive(), "")
        self.assertEqual(language_pref.set("en", "en"), {"ui": "en", "reply": "en"})
        self.assertEqual(language_pref.get(), {"ui": "en", "reply": "en"})
        self.assertIn("English", language_pref.directive())
        language_pref.set("zh", "zh")
        self.assertIn("简体中文", language_pref.directive())
        language_pref.set("zh", "auto")

    def test_rejects_unknown_values(self):
        with self.assertRaises(ValueError):
            language_pref.set("fr", "auto")
        with self.assertRaises(ValueError):
            language_pref.set("zh", "de")


if __name__ == "__main__":
    unittest.main(verbosity=2)
