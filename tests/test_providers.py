import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="Seow-provider-test-")
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import providers  # noqa: E402


class ProviderTests(unittest.TestCase):
    def test_config_round_trip_and_catalog(self):
        providers.save_config([
            {"id": "gemini", "apiKey": "test-key", "baseUrl": "https://example.test/v1beta", "modelsText": "gm-1, gm-2"},
            {"id": "qwen", "apiKey": "qk", "modelsText": "qw-1"},
        ])
        cat = providers.catalog()
        ids = [x["id"] for x in cat]
        self.assertIn("gemini:gm-1", ids)
        self.assertIn("qwen:qw-1", ids)
        self.assertFalse(any("claude" in x.lower() for x in ids))
        admin = providers.admin()
        gem = next(x for x in admin["providers"] if x["id"] == "gemini")
        self.assertTrue(gem["hasKey"])
        self.assertNotIn("test-key", str(admin))
        self.assertNotIn("claude", [x["id"] for x in admin["providers"]])
        self.assertNotIn("anthropic", [x["protocol"] for x in admin["providers"]])
        self.assertEqual(providers.short_label("qwen:qw-1"), "Qwen")

    def test_unknown_values_rejected(self):
        with self.assertRaises(ValueError):
            providers.save_config([{"id": "nope"}])
        with self.assertRaises(ValueError):
            providers.save_config([{"id": "gemini", "baseUrl": "javascript:alert(1)"}])

    def _run_stream(self, model, lines):
        old = providers._post
        class Resp:
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def __iter__(self): return iter([(x + "\n").encode() for x in lines])
        try:
            providers._post = lambda *a, **k: Resp()
            out = []
            text, usage = providers.chat(model, "hello", out.append, threading.Event())
            return text, "".join(out), usage
        finally:
            providers._post = old

    def test_gemini_sse(self):
        providers.save_config([{"id": "gemini", "apiKey": "k", "modelsText": "gm-1"}])
        text, streamed, usage = self._run_stream("gemini:gm-1", [
            'data: {"candidates":[{"content":{"parts":[{"text":"Hel"}]}}]}',
            'data: {"candidates":[{"content":{"parts":[{"text":"lo"}]}}],"usageMetadata":{"promptTokenCount":3,"candidatesTokenCount":2}}'])
        self.assertEqual(text, "Hello")
        self.assertEqual(streamed, "Hello")
        self.assertEqual(usage["totalTokens"], 5)

    def test_no_claude_provider_aliases_or_protocol(self):
        with self.assertRaises(ValueError):
            providers.save_config([{"id": "claude", "apiKey": "k", "modelsText": "cl-1"}])
        with self.assertRaises(ValueError):
            providers.save_config([{"id": "openai", "baseUrl": "https://api.anthropic.com", "modelsText": "x"}])
        with self.assertRaises(ValueError):
            providers.save_config([{"id": "openai", "baseUrl": "https://gateway.example/v1", "modelsText": "claude-sonnet-5"}])
        with self.assertRaises(ValueError):
            providers.save_config([{"id": "qwen", "modelsText": "qw-ok\nAnthropic-Claude-alias"}])
        with self.assertRaises(ValueError):
            providers._entry("claude:cl-1")
        with self.assertRaises(ValueError):
            providers._entry("openai:claude-sonnet-5")
        with patch.object(providers, "_post", side_effect=AssertionError("must not open a Claude transport")):
            with self.assertRaises(ValueError):
                providers.chat("claude:cl-1", "hello", lambda _:None, threading.Event())
        import workflows, open_dispatch, appearance
        wf = workflows.builtin_review_loop()
        next(n for n in wf["nodes"] if n["type"] == "agent")["role"] = "claude:cl-1"
        with self.assertRaises(ValueError):
            workflows.normalize(wf)
        self.assertIsNone(open_dispatch.MODEL.fullmatch("claude:cl-1"))
        self.assertNotIn("claude", [x.lower() for x in appearance.AVATAR_KEYS])

    def test_legacy_claude_config_is_ignored_and_scrubbed(self):
        import json
        providers._path().parent.mkdir(parents=True, exist_ok=True)
        providers._path().write_text(json.dumps({
            "claude": {"apiKey": "legacy-claude-key", "models": ["claude-sonnet-4-5"]},
            "openai": {"apiKey": "ordinary-key", "baseUrl": "https://gateway.example/v1", "models": ["gpt-4o", "claude-sonnet-5"]},
        }), encoding="utf-8")
        admin = providers.admin()
        self.assertNotIn("claude", [x["id"] for x in admin["providers"]])
        self.assertNotIn("anthropic", [x["protocol"] for x in admin["providers"]])
        self.assertNotIn("legacy-claude-key", str(admin))
        openai = next(x for x in admin["providers"] if x["id"] == "openai")
        self.assertEqual(openai["models"], ["gpt-4o"])
        self.assertEqual([x["id"] for x in providers.catalog()], ["openai:gpt-4o"])
        providers._write(providers._read())
        raw = providers._path().read_text(encoding="utf-8")
        self.assertNotIn("legacy-claude-key", raw)
        self.assertNotIn("claude", raw.lower())

    def test_openai_compatible_sse(self):
        providers.save_config([{"id": "qwen", "apiKey": "k", "modelsText": "qw-1"}])
        text, streamed, _ = self._run_stream("qwen:qw-1", [
            'data: {"choices":[{"delta":{"content":"Hi"}}],"usage":{"prompt_tokens":2,"completion_tokens":1}}',
            "data: [DONE]"])
        self.assertEqual(text, "Hi")
        self.assertEqual(streamed, "Hi")


if __name__ == "__main__":
    unittest.main(verbosity=2)
