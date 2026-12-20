"""Isolated regression tests for persistent-goal continuation (no real model calls)."""
import copy
import os
import queue
import shutil
import sys
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parents[1]
TMP = Path(tempfile.mkdtemp(prefix="Selkimi-goal-test-"))
os.environ["LOCALAPPDATA"] = str(TMP)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import handoff  # noqa: E402
import jobs  # noqa: E402
import takeover  # noqa: E402


def wait_for(predicate, timeout=2.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.005)
    return predicate()


class GoalRecoveryTests(unittest.TestCase):
    def setUp(self):
        for timer in list(jobs.retry_timers.values()):
            timer.cancel()
        jobs.retry_timers.clear()
        jobs.active.clear()
        jobs.tasks = {}
        jobs.q = queue.Queue()
        self.saved_delays = (
            jobs.GOAL_REPAIR_RETRY_DELAY,
            jobs.GOAL_RECOVER_RETRY_DELAY,
            jobs.GOAL_STALL_RETRY_DELAY,
            jobs.GOAL_REVIEW_RETRY_DELAY,
        )
        jobs.GOAL_REPAIR_RETRY_DELAY = 0.03
        jobs.GOAL_RECOVER_RETRY_DELAY = 0.03
        jobs.GOAL_STALL_RETRY_DELAY = 0.03
        jobs.GOAL_REVIEW_RETRY_DELAY = 0.03

    def tearDown(self):
        for timer in list(jobs.retry_timers.values()):
            timer.cancel()
        jobs.retry_timers.clear()
        jobs.active.clear()
        (jobs.GOAL_REPAIR_RETRY_DELAY,
         jobs.GOAL_RECOVER_RETRY_DELAY,
         jobs.GOAL_STALL_RETRY_DELAY,
         jobs.GOAL_REVIEW_RETRY_DELAY) = self.saved_delays

    def make_task(self, **overrides):
        root = "C:/fake/project"
        task = {
            "id": uuid.uuid4().hex, "title": "goal test", "mode": "team", "status": "异常",
            "messages": [{"who": "我", "text": "goal"}, {"who": "GPT", "text": "old feedback"}],
            "steps": [{"title": "x", "who": "DS", "state": "进行中"}], "changes": [],
            "project": root, "skills": [], "time": time.time(), "route": "handoff", "error": "",
            "assessment": {"outcome": "team", "complexity": "medium"},
            "goalRun": {"round": 5, "root": root, "write": True, "question": "goal"},
            "checkpoint": {"root": root, "question": "goal", "write": True, "plan": {"files": []}},
            "revision": "需修改：old feedback", "gptModel": "", "dsModel": "deepseek-flash",
        }
        task.update(overrides)
        jobs.tasks[task["id"]] = task
        jobs.save(task)
        return task

    def finish(self, task, route="handoff", write=True, cancel=None):
        jobs.active.pop(task["id"], None)
        jobs.goal_after_task(task, route, write, cancel or threading.Event())

    def test_retry_classification_and_legacy_wait_kinds(self):
        self.assertTrue(jobs.goal_retryable_error("等待超时。没有自动重试。"))
        self.assertTrue(jobs.goal_retryable_error("GPT 接入失败。usage limit"))
        self.assertTrue(jobs.goal_retryable_error("两次 DS 输出未通过本地校验：补丁超过单次审查预算"))
        self.assertFalse(jobs.goal_retryable_error("项目目录已变化，请重新选择"))
        self.assertFalse(jobs.goal_retryable_error("源文件已变化，需要重新检索和生成补丁"))
        self.assertEqual(jobs.goal_wait_kind({"goalRun": {}, "error": "自动修复未通过，已保留进度。点击继续目标重新规划。"}), "recoverable")
        self.assertEqual(jobs.goal_wait_kind({"goalRun": {}, "error": "连续两轮反馈相同，等待补充材料"}), "stalled")
        self.assertEqual(jobs.goal_wait_kind({"goalRun": {}, "error": "需要用户提供真实实验数据"}), "input")

    def test_transient_failures_auto_repair_then_schedule_new_round(self):
        task = self.make_task(status="异常", error="等待超时。没有自动重试。")
        self.finish(task)
        self.assertEqual(task["status"], "排队中")
        self.assertEqual(task["autoRepairs"], 1)
        self.assertEqual(task["recovery"], "等待超时。没有自动重试。")
        self.assertTrue(task["retryMax"])
        self.assertIn(task["id"], jobs.active)
        queued = jobs.q.get_nowait()
        self.assertIs(queued[0], task)
        self.assertEqual(queued[1], "handoff")
        self.assertIn("自动恢复（1/3）", task["messages"][-1]["text"])

        for n in (2, 3):
            jobs.active.pop(task["id"], None)
            task.update(status="异常", error="两次 DS 输出未通过本地校验：补丁超过单次审查预算")
            self.finish(task)
            self.assertEqual(task["status"], "排队中")
            self.assertEqual(task["autoRepairs"], n)
            jobs.q.get_nowait()

        jobs.active.pop(task["id"], None)
        task.update(status="异常", error="两次 DS 输出未通过本地校验：补丁超过单次审查预算")
        before_round = task["goalRun"]["round"]
        self.finish(task)
        self.assertEqual(task["status"], "目标等待")
        self.assertEqual(task["goalRun"]["waitKind"], "recoverable")
        self.assertNotIn(task["id"], jobs.active)
        self.assertTrue(jobs.q.empty())
        self.assertTrue(task["goalRun"].get("autoResumeAt"))
        self.assertIn(task["id"], jobs.retry_timers)

        self.assertTrue(wait_for(lambda: task["status"] == "排队中" and not jobs.q.empty()))
        self.assertEqual(task["goalRun"]["round"], before_round + 1)
        self.assertNotIn("autoResumeAt", task["goalRun"])
        self.assertNotIn("waitKind", task["goalRun"])
        self.assertNotIn("autoRepairs", task)
        self.assertNotIn("checkpoint", task)
        self.assertNotIn("recovery", task)
        self.assertIn(task["id"], jobs.active)
        new_round = jobs.q.get_nowait()
        self.assertIs(new_round[0], task)
        self.assertEqual(new_round[1], "handoff")

    def test_hard_error_pauses_without_model_retry(self):
        task = self.make_task(status="异常", error="项目目录已变化，请重新选择。")
        self.finish(task)
        self.assertEqual(task["status"], "目标等待")
        self.assertEqual(task["goalRun"]["waitKind"], "blocked")
        self.assertNotIn("autoResumeAt", task["goalRun"])
        self.assertNotIn(task["id"], jobs.active)
        self.assertTrue(jobs.q.empty())
        self.assertFalse(jobs.retry_timers)
        self.assertIn("需要人工处理", task["error"])

    def test_review_failure_retries_and_delays_but_ds_pending_review_waits(self):
        package = {"id": "a" * 32, "state": "待审查", "write": True, "chars": 10}
        task = self.make_task(status="待审查", error="交付包已保存。GPT 暂时不可用",
                              checkpoint=None, packages=[package], reviewFailed=True,
                              goalRun={"round": 5, "root": "C:/fake/project", "write": True, "question": "goal",
                                       "waitKind": "review-error"})
        for attempt in (1, 2):
            jobs.active.pop(task["id"], None)
            task.update(status="待审查", error="交付包已保存。GPT 暂时不可用", reviewFailed=True)
            task["goalRun"]["waitKind"] = "review-error"
            task["packages"][-1]["state"] = "待审查"
            self.finish(task)
            self.assertEqual(task["goalRun"]["reviewRetries"], attempt)
            self.assertEqual(task["status"], "排队中")
            item = jobs.q.get_nowait()
            self.assertEqual(item[1], "resume")
            self.assertIn(task["id"], jobs.active)

        jobs.active.pop(task["id"], None)
        task.update(status="待审查", error="交付包已保存。GPT 暂时不可用", reviewFailed=True)
        task["goalRun"]["waitKind"] = "review-error"
        task["packages"][-1]["state"] = "待审查"
        self.finish(task)
        self.assertEqual(task["goalRun"]["reviewRetries"], 3)
        self.assertEqual(task["status"], "待审查")
        self.assertEqual(task["goalRun"]["waitKind"], "review-error")
        self.assertNotIn(task["id"], jobs.active)
        self.assertTrue(jobs.q.empty())
        self.assertTrue(wait_for(lambda: task["status"] == "排队中" and not jobs.q.empty()))
        delayed = jobs.q.get_nowait()
        self.assertEqual(delayed[1], "resume")
        self.assertIn(task["id"], jobs.active)

        normal = self.make_task(status="待审查", error="", checkpoint=None, packages=[copy.deepcopy(package)],
                                goalRun={"round": 5, "root": "C:/fake/project", "write": True, "question": "goal"})
        before_q = jobs.q.qsize()
        self.finish(normal)
        self.assertEqual(normal["status"], "待审查")
        self.assertNotIn(normal["id"], jobs.active)
        self.assertEqual(jobs.q.qsize(), before_q)

    def test_repeated_feedback_schedules_strategy_reset_and_progress_resets_counters(self):
        task = self.make_task(status="需修改", revision="需修改：same", autoRepairs=2,
                              goalRun={"round": 5, "root": "C:/fake/project", "write": True, "question": "goal",
                                       "reviewRetries": 2})
        task["messages"][-1] = {"who": "GPT", "text": "same"}
        before_round = task["goalRun"]["round"]
        self.finish(task, write=False)
        self.assertEqual(task["status"], "目标等待")
        self.assertEqual(task["goalRun"]["waitKind"], "stalled")
        self.assertEqual(task["goalRun"]["stalled"], 1)
        self.assertTrue(wait_for(lambda: task["status"] == "排队中" and not jobs.q.empty()))
        self.assertEqual(task["goalRun"]["round"], before_round + 1)
        self.assertNotIn("autoResumeAt", task["goalRun"])
        self.assertNotIn("checkpoint", task)
        self.assertIn(task["id"], jobs.active)
        item = jobs.q.get_nowait()
        self.assertEqual(item[1], "handoff")

        jobs.active.pop(task["id"], None)
        task["messages"][-1] = {"who": "GPT", "text": "different feedback"}
        task.update(status="需修改", autoRepairs=2, checkpoint=None)
        task["goalRun"]["stalled"] = 1
        task["goalRun"]["reviewRetries"] = 2
        self.finish(task, write=True)
        self.assertEqual(task["status"], "排队中")
        self.assertEqual(task["revision"], "需修改：different feedback")
        self.assertNotIn("autoRepairs", task)
        self.assertNotIn("stalled", task["goalRun"])
        self.assertNotIn("reviewRetries", task["goalRun"])
        jobs.q.get_nowait()

    def test_resume_saved_goals_after_restart_respects_stop_input_and_ds_pending_review(self):
        actions = []
        legacy = self.make_task(status="目标等待", error="自动修复未通过，已保留进度。点击继续目标重新规划。")
        actions.append((legacy, "handoff"))
        input_wait = self.make_task(status="目标等待", error="请用户确认实验口径",
                                    goalRun={"round": 3, "root": "C:/fake/project", "write": True, "question": "goal",
                                             "waitKind": "input"})
        ds_pending = self.make_task(status="待审查", error="", checkpoint=None,
                                    packages=[{"id": "b" * 32, "state": "待审查", "write": True, "chars": 1}],
                                    goalRun={"round": 2, "root": "C:/fake/project", "write": True, "question": "goal"})
        review_error = self.make_task(status="待审查", error="交付包已保存。临时网络错误", checkpoint=None,
                                      packages=[{"id": "c" * 32, "state": "待审查", "write": True, "chars": 1}])
        actions.append((review_error, "resume"))
        interrupted = self.make_task(status="已中断", error="")
        actions.append((interrupted, "handoff"))
        interrupted_review = self.make_task(status="已中断", error="", checkpoint=None,
                                            packages=[{"id": "e" * 32, "state": "待审查", "write": True, "chars": 1}])
        actions.append((interrupted_review, "resume"))
        stopped = self.make_task(status="已停止", error="")
        stopped.pop("goalRun")
        jobs.resume_saved_goals()
        got = {}
        while not jobs.q.empty():
            item = jobs.q.get_nowait()
            got[item[0]["id"]] = item
        for task, route in actions:
            self.assertIn(task["id"], got)
            self.assertEqual(got[task["id"]][1], route)
            self.assertEqual(task["status"], "排队中")
            self.assertIn(task["id"], jobs.active)
            self.assertNotIn("waitKind", task["goalRun"])
            self.assertNotIn("autoResumeAt", task["goalRun"])
        for task in (input_wait, ds_pending, stopped):
            self.assertNotIn(task["id"], got)
            self.assertNotIn(task["id"], jobs.active)
        self.assertEqual(input_wait["status"], "目标等待")
        self.assertEqual(ds_pending["status"], "待审查")
        self.assertEqual(stopped["status"], "已停止")
        self.assertNotIn("goalRun", stopped)

    def test_no_patch_or_review_character_budget(self):
        self.assertFalse(hasattr(handoff, "PATCH_CHAR_LIMIT"))
        self.assertFalse(hasattr(handoff, "REVIEW_CHAR_LIMIT"))
        self.assertFalse(hasattr(handoff, "REVIEW_SAFETY_LIMIT"))
        source = (ROOT / "handoff.py").read_text(encoding="utf-8")
        self.assertNotIn("补丁超过单次审查预算", source)
        self.assertNotIn("len(patch)>", source)
        self.assertNotIn("len(review)>", source)

    def test_ds_takeover_pending_review_schedules_quota_recheck(self):
        package = {"id": "d" * 32, "state": "待审查", "write": True, "chars": 10}
        task = self.make_task(status="待审查", error="", checkpoint=None, packages=[package],
                              goalRun={"round": 5, "root": "C:/fake/project", "write": True, "question": "goal"})
        task["messages"][-1] = {"who": "DS", "text": "待审查 · DS 已初审，原项目未写入。材料不完整。"}
        old_delay = takeover.quota_retry_delay
        takeover.quota_retry_delay = lambda default=90: 0.03
        try:
            self.finish(task)
            self.assertEqual(task["goalRun"]["waitKind"], "quota-review")
            self.assertEqual(task["status"], "待审查")
            self.assertIn(task["id"], jobs.retry_timers)
            self.assertTrue(wait_for(lambda: task["status"] == "排队中" and not jobs.q.empty()))
            self.assertEqual(jobs.q.get_nowait()[1], "resume")
            self.assertIn(task["id"], jobs.active)
        finally:
            takeover.quota_retry_delay = old_delay


if __name__ == "__main__":
    try:
        unittest.main(verbosity=2)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
