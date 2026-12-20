"""Tests for the per-task GPT-quota recovery handoff (no real model calls)."""
import os
import queue
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="tolunce-recovery-test-")
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import jobs  # noqa: E402
import resources  # noqa: E402


class GptRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.old_metrics = {k: v for k, v in resources.metrics.items() if k in ("limits", "qtime")}
        resources.metrics["limits"] = [{"usedPercent": 100, "resetsAt": time.time() + 600}]
        self.old_tasks, self.old_q, self.old_save = jobs.tasks, jobs.q, jobs.save
        jobs.tasks = {}
        jobs.q = queue.Queue()
        jobs.save = lambda t: None

    def tearDown(self):
        resources.metrics.pop("limits", None)
        resources.metrics.update(self.old_metrics)
        jobs.tasks, jobs.q, jobs.save = self.old_tasks, self.old_q, self.old_save

    def task(self, **extra):
        t = {"id": "gpt-recovery-test", "title": "恢复测试", "status": "已完成",
             "messages": [{"who": "我", "text": "做一个复杂分析", "at": 1},
                          {"who": "DS", "text": "肥鱼已完成的阶段结果", "at": 2}],
             "steps": [], "events": [], "gptAutoResume": False, "route": "ds", "goalRun": None}
        t.update(extra)
        jobs.tasks[t["id"]] = t
        return t

    def test_toggle_waits_while_exhausted_and_arms_when_available(self):
        t = self.task()
        jobs.set_gpt_auto_resume(t, True)
        self.assertEqual(t["gptAutoState"]["phase"], "waiting")
        self.assertTrue(t["gptAutoResume"])
        resources.metrics["limits"] = [{"usedPercent": 25, "resetsAt": time.time() + 600}]
        t["status"] = "已完成"
        jobs.set_gpt_auto_resume(t, False)
        self.assertEqual(t["gptAutoState"]["phase"], "off")
        jobs.set_gpt_auto_resume(t, True)
        self.assertEqual(t["gptAutoState"]["phase"], "armed")
        jobs.set_gpt_auto_resume(t, False)
        self.assertFalse(t["gptAutoResume"])

    def test_quota_recovery_enqueues_one_ds_gpt_handoff(self):
        t = self.task(gptAutoResume=True, gptAutoState={"phase": "waiting"})
        jobs.gpt_recovery_tick()
        self.assertEqual(t["gptAutoState"]["phase"], "waiting")  # still capped
        self.assertTrue(jobs.q.empty())
        resources.metrics["limits"] = [{"usedPercent": 0, "resetsAt": time.time() - 1}]
        jobs.gpt_recovery_tick()
        self.assertEqual(t["gptAutoState"]["phase"], "queued")
        self.assertIn(t["id"], jobs.active)
        queued = jobs.q.get_nowait()
        self.assertEqual(queued[0]["id"], t["id"])
        self.assertEqual(queued[1], "gpt_resume")
        # another tick must not queue a duplicate
        jobs.gpt_recovery_tick()
        self.assertTrue(jobs.q.empty())
        jobs.active.pop(t["id"], None)

    def test_goal_mode_does_not_double_drive(self):
        t = self.task(gptAutoResume=True, goalRun={"round": 1})
        jobs.gpt_recovery_tick()
        self.assertEqual(t["gptAutoState"]["phase"], "goal_managed")
        self.assertTrue(jobs.q.empty())

    def test_handoff_summary_then_gpt_continues(self):
        resources.metrics["limits"] = [{"usedPercent": 0, "resetsAt": time.time() - 1}]
        t = self.task(gptAutoResume=True, gptAutoState={"phase": "queued", "resetAt": None}, status="进行中")
        seen = []
        old_ds, old_gpt = jobs.E.ds, jobs.E.gpt
        try:
            def fake_ds(prompt, stream, cancel, effort="low", selected="deepseek-flash"):
                seen.append(("DS", prompt))
                return "已完成阶段X，尚未完成Y，建议GPT下一步做Z。", {"model": "stub-ds", "totalTokens": 5}
            def fake_gpt(prompt, stream, cancel, selected="", **kwargs):
                seen.append(("GPT", prompt))
                self.assertIn("已完成阶段X", prompt)
                self.assertIn("本地工具箱", prompt)
                out = "已依据交接继续完成Z。"
                stream(out)
                return out, {"model": "stub-gpt", "totalTokens": 7, "effort": kwargs.get("effort")}
            jobs.E.ds, jobs.E.gpt = fake_ds, fake_gpt
            outcome = jobs.run_gpt_resume(t, threading.Event())
        finally:
            jobs.E.ds, jobs.E.gpt = old_ds, old_gpt
        self.assertEqual(outcome, "已完成")
        self.assertEqual([x[0] for x in seen], ["DS", "GPT"])
        self.assertEqual(t["gptAutoState"]["phase"], "done")
        self.assertTrue(any(m.get("who") == "DS" and m.get("autoRecovery") and "交接摘要" in m.get("text", "") for m in t["messages"]))
        self.assertTrue(any(m.get("who") == "GPT" and "已依据交接继续完成Z" in m.get("text", "") for m in t["messages"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
