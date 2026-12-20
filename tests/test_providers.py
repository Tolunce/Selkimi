import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="Selkimi-provider-test-")
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import providers  # noqa: E402


class ProviderTests(unittest.TestCase):
    def test_config_round_trip_and_catalog(self):
        providers.save_config([
            {"id": "gemini", "apiKey": "test-key", "baseUrl": "https://example.test/v1beta", "modelsText": "gm-1, gm-2"},
            {"id": "claude", "apiKey": "ck", "modelsText": "cl-1"},
            {"id": "qwen", "apiKey": "qk", "modelsText": "qw-1"},
        ])
        cat = providers.catalog()
        ids = [x["id"] for x in cat]
        self.assertIn("gemini:gm-1", ids)
        self.assertIn("claude:cl-1", ids)
        self.assertIn("qwen:qw-1", ids)
        admin = providers.admin()
        gem = next(x for x in admin["providers"] if x["id"] == "gemini")
        self.assertTrue(gem["hasKey"])
        self.assertNotIn("test-key", str(admin))
        self.assertEqual(providers.short_label("claude:cl-1"), "Claude")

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

    def test_anthropic_sse(self):
        providers.save_config([{"id": "claude", "apiKey": "k", "modelsText": "cl-1"}])
        text, streamed, _ = self._run_stream("claude:cl-1", [
            'event: content_block_delta',
            'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"Hello"}}',
            'data: {"type":"message_delta","usage":{"output_tokens":1}}'])
        self.assertEqual(text, "Hello")
        self.assertEqual(streamed, "Hello")

    def test_openai_compatible_sse(self):
        providers.save_config([{"id": "qwen", "apiKey": "k", "modelsText": "qw-1"}])
        text, streamed, _ = self._run_stream("qwen:qw-1", [
            'data: {"choices":[{"delta":{"content":"Hi"}}],"usage":{"prompt_tokens":2,"completion_tokens":1}}',
            "data: [DONE]"])
        self.assertEqual(text, "Hi")
        self.assertEqual(streamed, "Hi")


if __name__ == "__main__":
    unittest.main(verbosity=2)
