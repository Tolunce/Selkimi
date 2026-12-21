"""Offline tests for the header quota snapshot (no external calls)."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("LOCALAPPDATA", tempfile.mkdtemp(prefix="Selkimi-quota-test-"))
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import jobs as J
import providers
import resources


class QuotaSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.old_metrics = dict(resources.metrics)
        resources.metrics.clear()

    def tearDown(self):
        resources.metrics.clear()
        resources.metrics.update(self.old_metrics)

    def test_gpt_windows_remaining_labels_and_staleness(self):
        now = 1_800_000_000.0
        resources.metrics.update(
            limits=[
                {"usedPercent": 100, "windowDurationMins": 300, "resetsAt": now + 60},
                {"usedPercent": 47, "windowDurationMins": 10080, "resetsAt": now + 86400},
            ],
            qtime=now - 10,
        )
        snap = resources.quota_snapshot(now=now)
        self.assertEqual(snap["gpt"]["status"], "ok")
        self.assertFalse(snap["gpt"]["stale"])
        first, weekly = snap["gpt"]["windows"]
        self.assertEqual(first["label"], "5 小时")
        self.assertEqual(first["remainingPercent"], 0)
        self.assertEqual(weekly["label"], "每周")
        self.assertEqual(weekly["usedPercent"], 47)
        self.assertEqual(weekly["remainingPercent"], 53)
        self.assertEqual(weekly["resetsAt"], now + 86400)

        resources.metrics["qtime"] = now - 241
        snap = resources.quota_snapshot(now=now)
        self.assertEqual(snap["gpt"]["status"], "stale")
        self.assertTrue(snap["gpt"]["stale"])
        self.assertEqual(len(snap["gpt"]["windows"]), 2)

        resources.metrics.update(qtime=now, quotaError="暂时无法读取")
        snap = resources.quota_snapshot(now=now)
        self.assertEqual(snap["gpt"]["status"], "stale")
        self.assertEqual(snap["gpt"]["error"], "暂时无法读取")

        resources.metrics.clear()
        self.assertEqual(resources.quota_snapshot(now=now)["gpt"]["status"], "loading")
        resources.metrics["quotaError"] = "暂时无法读取"
        self.assertEqual(resources.quota_snapshot(now=now)["gpt"]["status"], "error")

    def test_deepseek_balance_today_usage_and_freshness(self):
        now = 1_800_000_000.0
        resources.metrics.update(balance=68.30936, currency="CNY", todayUsage=25.385318,
                                 usageDate="2026-12-20", btime=now - 5)
        snap = resources.quota_snapshot(now=now)
        ds = snap["deepseek"]
        self.assertEqual(ds["status"], "ok")
        self.assertFalse(ds["stale"])
        self.assertEqual(ds["balance"], 68.30936)
        self.assertEqual(ds["todayUsage"], 25.385318)
        self.assertEqual(ds["currency"], "CNY")
        self.assertEqual(ds["usageDate"], "2026-12-20")

        resources.metrics["btime"] = now - 181
        ds = resources.quota_snapshot(now=now)["deepseek"]
        self.assertEqual(ds["status"], "stale")
        self.assertTrue(ds["stale"])
        self.assertEqual(ds["balance"], 68.30936)

        resources.metrics["balanceError"] = "FileNotFoundError"
        ds = resources.quota_snapshot(now=now)["deepseek"]
        self.assertEqual(ds["status"], "stale")
        self.assertIn("FileNotFoundError", ds["error"])

        resources.metrics.clear()
        self.assertEqual(resources.quota_snapshot(now=now)["deepseek"]["status"], "loading")

    def test_balance_reader_keeps_today_usage_and_currency(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            usage = home / ".dsh" / ".dshw-usage.json"
            usage.parent.mkdir()
            usage.write_text(json.dumps({
                "lastBalance": 12.5, "todayUsage": 3.25, "date": "2026-12-20",
                "accounting": {"active": "book", "books": {"book": {"currency": "CNY", "lastAt": 1800000000000}}},
            }), encoding="utf-8")
            with patch.object(resources, "H", home):
                resources.balance()
        self.assertEqual(resources.metrics["balance"], 12.5)
        self.assertEqual(resources.metrics["currency"], "CNY")
        self.assertEqual(resources.metrics["todayUsage"], 3.25)
        self.assertEqual(resources.metrics["usageDate"], "2026-12-20")
        self.assertEqual(resources.metrics["btime"], 1800000000.0)

    def test_state_exposes_quota_snapshot(self):
        state = J.state("")
        self.assertIn("quotas", state)
        self.assertIn("gpt", state["quotas"])
        self.assertIn("deepseek", state["quotas"])
        self.assertTrue(any(x["id"] == "gemini" for x in state["quotas"]["others"]))


class ProviderQuotaOverviewTests(unittest.TestCase):
    def test_overview_reports_configuration_without_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(providers, "_path", lambda: Path(tmp) / "providers.json"):
                providers.save_config([
                    {"id": "gemini", "apiKey": "secret-gemini-key", "modelsText": "gm-1\ngm-2"},
                    {"id": "claude", "modelsText": "cl-1"},
                ])
                rows = providers.quota_overview()
        by_id = {x["id"]: x for x in rows}
        self.assertTrue(by_id["gemini"]["configured"])
        self.assertEqual(by_id["gemini"]["modelCount"], 2)
        self.assertEqual(by_id["gemini"]["label"], "Gemini")
        self.assertFalse(by_id["claude"]["configured"])
        self.assertEqual(by_id["claude"]["modelCount"], 0)
        self.assertNotIn("secret-gemini-key", json.dumps(rows, ensure_ascii=False))
        self.assertNotIn("apiKey", rows[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
