"""Mid-run user steering (插话): queue semantics and model-loop delivery."""
import os
import importlib.util
import sys
import tempfile
import threading
import unittest
from pathlib import Path

_TMP = tempfile.TemporaryDirectory(prefix="Selkimi-interjection-test-")
os.environ["LOCALAPPDATA"] = _TMP.name
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import interjection  # noqa: E402
import jobs  # noqa: E402
import toolbox  # noqa: E402


class InterjectionQueueTests(unittest.TestCase):
    def test_enqueue_claim_records_once_and_clears_queue(self):
        task = {"messages": [], "steerQueue": []}
        a = interjection.enqueue(task, "  把结论改成表格  ")
        b = interjection.enqueue(task, "再补充风险")
        self.assertTrue(a["id"] and b["id"])
        self.assertEqual(interjection.count(task), 2)
        self.assertEqual([x["text"] for x in interjection.pending(task)], ["把结论改成表格", "再补充风险"])
        # Pending items are not yet history: a task must not mistake them for its main request.
        self.assertEqual(task["messages"], [])

        block = interjection.claim(task)
        self.assertIn("用户中途插话", block)
        self.assertIn("把结论改成表格", block)
        self.assertIn("再补充风险", block)
        self.assertEqual(interjection.pending(task), [])
        self.assertEqual(interjection.count(task), 0)
        self.assertEqual(task["steerDelivered"], 2)
        self.assertEqual([m["text"] for m in interjection.delivered(task)], ["把结论改成表格", "再补充风险"])
        self.assertEqual(task["messages"], [])
        # Claiming twice must never duplicate a delivered steering message.
        self.assertEqual(interjection.claim(task), "")
        self.assertEqual(len(task["messages"]), 0)
        self.assertEqual(interjection.merge_into_messages(task), 2)
        self.assertTrue(all(m.get("steer") for m in task["messages"]))
        self.assertEqual([m["text"] for m in task["messages"]], ["把结论改成表格", "再补充风险"])
        self.assertEqual(interjection.delivered(task), [])
        self.assertEqual(interjection.merge_into_messages(task), 0)

    def test_empty_and_oversized_interjections_are_rejected(self):
        task = {"messages": []}
        with self.assertRaises(ValueError):
            interjection.enqueue(task, "  \n ")
        with self.assertRaises(ValueError):
            interjection.enqueue(task, "x" * (interjection.MAX_TEXT + 1))
        interjection.enqueue(task, "保留")
        dropped = interjection.clear(task)
        self.assertEqual([x["text"] for x in dropped], ["保留"])
        self.assertEqual(interjection.pending(task), [])
        self.assertEqual(task["messages"], [])

    def test_merge_places_interjection_before_the_streaming_answer_it_steered(self):
        task = {"messages": [{"who": "我", "text": "原任务", "at": 1},
                             {"who": "DS", "text": "", "at": 2, "partial": True}],
                "steerQueue": []}
        interjection.enqueue(task, "使用表格")
        interjection.claim(task)
        task["messages"][-1].update(text="原任务与表格的答复", partial=False)
        self.assertEqual(interjection.merge_into_messages(task), 1)
        self.assertEqual([m["who"] for m in task["messages"]], ["我", "我", "DS"])
        self.assertEqual(task["messages"][1]["text"], "使用表格")
        self.assertTrue(task["messages"][1]["steer"])


class InterjectionLoopTests(unittest.TestCase):
    def make_task(self):
        return {"id": "steer-loop-test", "project": _TMP.name,
                "messages": [{"who": "我", "text": "原任务", "at": 1}], "events": []}

    def test_steering_enqueued_during_tool_call_is_injected_at_next_step(self):
        task = self.make_task()
        prompts = []

        def invoke(prompt, sink):
            prompts.append(prompt)
            if len(prompts) == 1:
                # The user types this while the first model call is still running.
                interjection.enqueue(task, "改成蓝色")
                return '<<TOOL_CALL>>{"name":"fs_list","arguments":{"path":"."}}<<END>>', {"totalTokens": 1}
            sink("已按最新插话完成")
            return "已按最新插话完成", {"totalTokens": 2}

        out, usage = toolbox.agent_loop(task, "原任务", invoke, threading.Event(), actor="测试")
        self.assertEqual(out, "已按最新插话完成")
        self.assertIn("改成蓝色", prompts[1])
        self.assertIn("工具结果", prompts[1])
        self.assertEqual(usage["totalTokens"], 3)
        self.assertEqual(interjection.pending(task), [])
        self.assertEqual([m["text"] for m in interjection.delivered(task)], ["改成蓝色"])
        self.assertEqual(len(task["messages"]), 1)  # merged only after the run settles

    def test_steering_already_pending_is_in_the_first_prompt(self):
        task = self.make_task()
        interjection.enqueue(task, "先只列目录，不要修改")
        seen = []

        def invoke(prompt, sink):
            seen.append(prompt)
            sink("好的")
            return "好的", {"totalTokens": 1}

        out, _ = toolbox.agent_loop(task, "原任务", invoke, threading.Event(), actor="测试")
        self.assertEqual(out, "好的")
        self.assertEqual(len(seen), 1)
        self.assertIn("先只列目录，不要修改", seen[0])
        self.assertIn("优先级最高", seen[0])

    def test_delivered_steering_remains_visible_to_later_agent_calls(self):
        task = self.make_task()
        interjection.enqueue(task, "后续都使用中文小标题")

        def first(prompt, sink):
            sink("第一步完成")
            return "第一步完成", {"totalTokens": 1}

        toolbox.agent_loop(task, "第一步", first, threading.Event(), actor="测试")
        seen = []

        def second(prompt, sink):
            seen.append(prompt)
            sink("第二步完成")
            return "第二步完成", {"totalTokens": 1}

        toolbox.agent_loop(task, "第二步", second, threading.Event(), actor="测试")
        self.assertIn("后续都使用中文小标题", seen[0])
        self.assertIn("已经收到的用户中途插话", seen[0])

    def test_late_steering_after_final_answer_continues_same_call(self):
        task = self.make_task()
        message = {"text": ""}
        prompts = []

        def emit(chunk):
            message["text"] += chunk

        def invoke(prompt, sink):
            prompts.append(prompt)
            if len(prompts) == 1:
                sink("第一段答复")
                # Arrives after the visible final answer was streamed.
                interjection.enqueue(task, "再补充第二点")
                return "第一段答复", {"totalTokens": 1}
            sink("第二段答复")
            return "第二段答复", {"totalTokens": 2}

        out, usage = toolbox.agent_loop(task, "原任务", invoke, threading.Event(),
                                        stream=emit, reset=lambda: message.update(text=""), actor="测试")
        self.assertEqual(len(prompts), 2)
        self.assertIn("再补充第二点", prompts[1])
        self.assertIn("第一段答复", prompts[1])
        self.assertEqual(out, "第一段答复第二段答复")
        self.assertEqual(message["text"], out)
        self.assertEqual(usage["totalTokens"], 3)
        self.assertEqual(sum(1 for m in interjection.delivered(task)), 1)

    def test_continuation_after_late_steer_keeps_earlier_answer_across_tool_round(self):
        task = self.make_task()
        message = {"text": ""}
        prompts = []

        def emit(chunk):
            message["text"] += chunk

        def reset():
            message["text"] = ""

        tool_call = '<<TOOL_CALL>>{"name":"fs_list","arguments":{"path":"."}}<<END>>'

        def invoke(prompt, sink):
            prompts.append(prompt)
            if len(prompts) == 1:
                sink("第一段答复")
                interjection.enqueue(task, "再核对目录后继续")
                return "第一段答复", {"totalTokens": 1}
            if len(prompts) == 2:
                sink("我先核对一下。")
                sink(tool_call)
                return "我先核对一下。" + tool_call, {"totalTokens": 2}
            sink("核对完成。")
            return "核对完成。", {"totalTokens": 3}

        out, usage = toolbox.agent_loop(task, "原任务", invoke, threading.Event(),
                                        stream=emit, reset=reset, actor="测试")
        self.assertEqual(len(prompts), 3)
        self.assertIn("再核对目录后继续", prompts[1])
        self.assertIn("工具结果", prompts[2])
        self.assertIn("第一段答复", prompts[2])
        self.assertNotIn("我先核对一下", prompts[2])  # half-baked tool preamble is discarded
        # The pre-tool prose is discarded, but the answer delivered before the
        # steering arrived must survive the tool-call reset.
        self.assertEqual(message["text"], "第一段答复核对完成。")
        self.assertEqual(out, message["text"])
        self.assertEqual(usage["totalTokens"], 6)

    def test_jobs_interject_rejects_sensitive_text_and_queues_normal_text(self):
        task = {"id": "jobs-interject-test", "messages": [], "steerQueue": []}
        old_save = jobs.save
        try:
            jobs.save = lambda t: None
            with self.assertRaises(ValueError):
                jobs.interject(task, "password=hunter2")
            item = jobs.interject(task, "改用简短表格")
            self.assertEqual(item["text"], "改用简短表格")
            self.assertEqual([x["text"] for x in interjection.pending(task)], ["改用简短表格"])
        finally:
            jobs.save = old_save

    def test_pending_interjection_left_after_run_gets_a_follow_up_step(self):
        task = {"id": "interject-fallback-test", "messages": [], "steps": [], "mode": "auto",
                "route": "workflow", "status": "已完成"}
        interjection.enqueue(task, "最后再补一张表")
        queued, old_put, old_save = [], jobs.q.put, jobs.save
        try:
            jobs.q.put = lambda item: queued.append(item)
            jobs.save = lambda t: None
            route = jobs.queue_interjection_continuation(task, "workflow", False)
        finally:
            jobs.q.put, jobs.save = old_put, old_save
            jobs.active.pop(task["id"], None)
        self.assertEqual(route, "ds")
        self.assertEqual(task["status"], "排队中")
        self.assertEqual(task["route"], "ds")
        self.assertEqual(task["previousRoute"], "workflow")
        self.assertEqual(interjection.count(task), 1)  # claimed by the next agent_loop
        self.assertEqual(len(queued), 1)
        self.assertEqual(queued[0][1], "ds")

    def test_http_api_interject_requires_running_task_and_stop_clears_pending(self):
        spec = importlib.util.spec_from_file_location("Selkimi_main_test", str(ROOT / "main.pyw"))
        main = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(main)
        tid = "api-interject-test"
        task = {"id": tid, "messages": [], "steerQueue": [], "steps": [], "status": "进行中",
                "skills": [], "mode": "ds", "project": "", "time": 1, "gptEffort": "auto", "dsEffort": "auto"}
        jobs.tasks[tid] = task
        jobs.active[tid] = threading.Event()
        try:
            with self.assertRaises(ValueError):
                main.api({"op": "interject", "id": tid, "text": "password=hunter2"})
            main.api({"op": "interject", "id": tid, "text": "改为表格输出"})
            self.assertEqual([x["text"] for x in interjection.pending(task)], ["改为表格输出"])
            main.api({"op": "stop", "id": tid})
            self.assertTrue(jobs.active[tid].is_set())
            self.assertEqual(task["status"], "停止中")
            self.assertEqual(interjection.pending(task), [])
            jobs.active.pop(tid, None)
            with self.assertRaises(ValueError):
                main.api({"op": "interject", "id": tid, "text": "任务已结束后不应入队"})
        finally:
            jobs.tasks.pop(tid, None)
            jobs.active.pop(tid, None)


if __name__ == "__main__":
    unittest.main(verbosity=2)
