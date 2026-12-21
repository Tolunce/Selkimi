"""Pure/stubbed tests for tiered sub-agent workflows and folded chat cards."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

_TMP = tempfile.TemporaryDirectory(prefix="Selkimi-wf-test-")
os.environ["LOCALAPPDATA"] = _TMP.name  # keep tests away from the live DualDeskData directory
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import chat_cards  # noqa: E402
import jobs  # noqa: E402
import workflows  # noqa: E402


class WorkflowDefinitions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="Selkimi-wf-store-")
        self.old_db = workflows.DB
        workflows.DB = Path(self.tmp.name) / "workflows.json"

    def tearDown(self):
        workflows.DB = self.old_db
        self.tmp.cleanup()

    def test_builtins_seed_and_validate(self):
        items = workflows.load_all()
        self.assertEqual([x["id"] for x in items], ["builtin-review-loop", "builtin-quick-pair", "builtin-agent-teams", "builtin-long-horizon", "builtin-research"])
        for item in items:
            normalized = workflows.normalize(item)
            self.assertEqual(normalized["id"], item["id"])
            self.assertEqual(len(normalized["nodes"]), len(item["nodes"]))
            self.assertEqual({e["when"] for e in normalized["edges"]} <= {"always", "pass", "fail"}, True)

    def test_agent_teams_has_four_roles_and_parallel_review(self):
        wf = workflows.normalize(workflows.builtin_agent_teams())
        roles = {n.get("teamRole") for n in wf["nodes"] if n["type"] == "agent"}
        self.assertEqual(roles, {"team-lead", "implementer", "reviewer", "debugger"})
        par = next(n for n in wf["nodes"] if n["type"] == "parallel")
        self.assertEqual(len(par["branches"]), 3)
        self.assertEqual(par["join"], "gate")
        impl = next(n for n in wf["nodes"] if n.get("teamRole") == "implementer")
        self.assertTrue(impl["owns"])
        custom = workflows.normalize({"nodes": [
            {"id": "a", "type": "agent", "role": "DS", "teamRole": "implementer", "owns": "src/a.py, tests/test_a.py", "prompt": "x"},
            {"id": "b", "type": "parallel", "branches": ["a"], "join": "a", "title": "p"},
        ]})
        self.assertEqual(custom["nodes"][0]["owns"], ["src/a.py", "tests/test_a.py"])

    def test_invalid_definitions_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "至少需要一个节点"):
            workflows.normalize({"nodes": []})
        with self.assertRaisesRegex(ValueError, "role 必须是 GPT 或 DS"):
            workflows.normalize({"nodes": [{"type": "agent", "role": "R2D2", "prompt": "x"}]})
        with self.assertRaisesRegex(ValueError, "缺少 prompt"):
            workflows.normalize({"nodes": [{"type": "agent", "role": "DS"}]})

    def test_save_update_delete_roundtrip(self):
        wf = workflows.builtin_pair()
        wf["id"] = ""
        saved = workflows.save(wf)
        self.assertRegex(saved["id"], r"^wf_")
        saved["name"] = "改过的名字"
        again = workflows.save(saved)
        self.assertEqual(again["id"], saved["id"])
        names = [x["name"] for x in workflows.load_all()]
        self.assertIn("改过的名字", names)
        self.assertTrue(workflows.delete(saved["id"]))
        self.assertNotIn(saved["id"], [x["id"] for x in workflows.load_all()])

    def test_default_workflow_persists_drives_new_groups_and_falls_back(self):
        items = workflows.load_all()
        self.assertEqual([x["id"] for x in items if x.get("isDefault")], ["builtin-review-loop"])
        self.assertEqual(workflows.default_workflow()["id"], "builtin-review-loop")
        wf = workflows.builtin_long_horizon()
        wf["id"] = ""
        wf["name"] = "我的默认工作流"
        saved = workflows.save(wf)
        workflows.set_default(saved["id"])
        items = workflows.load_all()
        self.assertEqual([x["id"] for x in items if x.get("isDefault")], [saved["id"]])
        current = workflows.default_workflow()
        self.assertEqual(current["id"], saved["id"])
        self.assertNotIn("isDefault", current)
        task = jobs.defaults({})
        self.assertEqual(task["groupFlow"]["id"], saved["id"])
        self.assertNotIn("isDefault", task["groupFlow"])
        with self.assertRaises(ValueError):
            workflows.set_default("missing-workflow")
        # A legacy document without the key resolves to the review loop and is upgraded.
        raw = json.loads(workflows.DB.read_text(encoding="utf-8"))
        raw.pop("defaultWorkflowId")
        workflows.DB.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(workflows.default_workflow()["id"], "builtin-review-loop")
        self.assertIn("defaultWorkflowId", json.loads(workflows.DB.read_text(encoding="utf-8")))
        # Deleting the default never leaves new groups pointing at a missing workflow.
        workflows.set_default(saved["id"])
        self.assertTrue(workflows.delete(saved["id"]))
        self.assertNotEqual(workflows.default_workflow()["id"], saved["id"])
        self.assertIn(workflows.default_workflow()["id"], [x["id"] for x in workflows.load_all()])

    def test_graph_routing_and_verdict(self):
        wf = workflows.builtin_review_loop()
        gate = workflows.node_by_id(wf, "gate")
        self.assertEqual(gate["type"], "gate")
        self.assertEqual(workflows.choose_next(wf, "gate", True), "done")
        self.assertEqual(workflows.choose_next(wf, "gate", False), "deliver")
        self.assertEqual(workflows.choose_next(wf, "deliver", None), "review")
        self.assertEqual(workflows.choose_next(wf, "done", None), None)
        self.assertIs(workflows.workflow_passed("意见\n[PASS]"), True)
        self.assertIs(workflows.workflow_passed("意见\n[REVISE]"), False)
        self.assertIs(workflows.workflow_passed('{"pass": false, "comment": "x"}'), False)
        self.assertIs(workflows.workflow_passed("未通过"), False)
        self.assertIs(workflows.workflow_passed("没有标记"), None)


class WorkflowRunner(unittest.TestCase):
    def setUp(self):
        self._save = jobs.save
        jobs.save = lambda task: None
        self._gpt, self._ds = jobs.E.gpt, jobs.E.ds
        self.review_replies = []

    def tearDown(self):
        jobs.save = self._save
        jobs.E.gpt, jobs.E.ds = self._gpt, self._ds

    def _install_engines(self, always_revise=False):
        state = {"review_calls": 0, "ds_calls": 0, "gpt_calls": 0, "always_revise": always_revise}

        def fake_gpt(prompt, stream, cancel, selected="", **kwargs):
            state["gpt_calls"] += 1
            if "独立复核者" in prompt:
                state["review_calls"] += 1
                text = "尚需补充。\n[REVISE]" if (always_revise or state["review_calls"] == 1) else "满足验收。\n[PASS]"
            elif "规划者" in prompt:
                text = "计划：先做 A，再做 B。"
            else:
                text = "GPT 的最终回答。"
            stream(text)
            return text, {"model": "stub-gpt", "totalTokens": 11, "effort": kwargs.get("effort")}

        def fake_ds(prompt, stream, cancel, effort="low", selected="deepseek-flash"):
            state["ds_calls"] += 1
            text = "执行结果 v" + str(state["ds_calls"])
            stream(text)
            return text, {"model": selected, "totalTokens": 7, "effort": effort}

        jobs.E.gpt, jobs.E.ds = fake_gpt, fake_ds
        return state

    def _task(self, wf):
        return {
            "id": "workflow-test-tmp", "status": "进行中",
            "messages": [{"who": "我", "text": "帮我完成测试任务", "at": 1}],
            "steps": [], "events": [],
            "workflowRun": {"id": wf["id"], "name": wf["name"], "tier": "advanced", "definition": wf},
        }

    def test_review_loop_has_dialogue_and_passes(self):
        state = self._install_engines()
        wf = workflows.builtin_review_loop()
        wf["id"] = "test-wf"
        task = self._task(wf)
        outcome = jobs.run_workflow(task, threading.Event())
        self.assertEqual(outcome, "已完成")
        self.assertEqual(state["review_calls"], 2)
        self.assertEqual(state["ds_calls"], 2)
        # one user message + five agent messages (including the revision round)
        self.assertEqual(len(task["messages"]), 6)
        agents = task["messages"][1:]
        self.assertEqual([m["who"] for m in agents], ["GPT", "DS", "GPT", "DS", "GPT"])
        self.assertEqual(agents[0]["persona"], "① GPT 规划")
        self.assertTrue(all(m["partial"] is False for m in agents))
        self.assertTrue(all(m["workflow"] == wf["name"] for m in agents))
        self.assertEqual(len(task["steps"]), 8)
        log = next(e for e in task["events"] if e["type"] == "log")
        self.assertEqual(log["status"], "ok")
        self.assertTrue(any("需修改" in line for line in log["lines"]))
        self.assertTrue(any("通过" in line for line in log["lines"]))
        self.assertEqual(task["workflowRun"]["status"], "已完成")

    def test_review_loop_stops_at_max_rounds(self):
        state = self._install_engines(always_revise=True)
        wf = workflows.builtin_review_loop()
        wf["id"] = "test-wf"
        task = self._task(wf)
        outcome = jobs.run_workflow(task, threading.Event())
        self.assertEqual(outcome, "需修改")
        self.assertEqual(state["review_calls"], 3)
        self.assertEqual(state["ds_calls"], 3)
        self.assertEqual(task["workflowRun"]["status"], "需修改")
        self.assertEqual(task["events"][0]["status"], "warn")

    def test_linear_workflow_without_gate(self):
        self._install_engines()
        wf = workflows.builtin_pair()
        wf["id"] = "test-pair"
        task = self._task(wf)
        outcome = jobs.run_workflow(task, threading.Event())
        self.assertEqual(outcome, "已完成")
        self.assertEqual([m["who"] for m in task["messages"][1:]], ["GPT", "DS", "GPT"])
        self.assertEqual(task["workflowRun"]["status"], "已完成")

    def test_parallel_review_branches_run_concurrently(self):
        lock = threading.Lock()
        active = {"now": 0, "peak": 0}
        def fake_gpt(prompt, stream, cancel, selected="", **kwargs):
            if "PARALLEL_REVIEW" in prompt:
                with lock:
                    active["now"] += 1
                    active["peak"] = max(active["peak"], active["now"])
                time.sleep(0.15)
                with lock:
                    active["now"] -= 1
                text = "逐项通过。\n[PASS]"
            else:
                text = "计划完成。"
            stream(text)
            return text, {"model": "stub-gpt", "totalTokens": 1, "effort": kwargs.get("effort")}
        jobs.E.gpt = fake_gpt
        wf = {
            "id": "test-parallel", "name": "并行审查测试", "start": "src", "max_steps": 20, "max_rounds": 1,
            "nodes": [
                {"id": "src", "type": "agent", "role": "GPT", "title": "lead", "prompt": "plan"},
                {"id": "par", "type": "parallel", "title": "并行审查", "branches": ["r1", "r2", "r3"], "join": "gate"},
                {"id": "r1", "type": "agent", "role": "GPT", "teamRole": "reviewer", "title": "审查1", "prompt": "PARALLEL_REVIEW one"},
                {"id": "r2", "type": "agent", "role": "GPT", "teamRole": "reviewer", "title": "审查2", "prompt": "PARALLEL_REVIEW two"},
                {"id": "r3", "type": "agent", "role": "GPT", "teamRole": "reviewer", "title": "审查3", "prompt": "PARALLEL_REVIEW three"},
                {"id": "gate", "type": "gate", "title": "gate"},
                {"id": "done", "type": "end", "title": "done"},
            ],
            "edges": [{"from": "src", "to": "par", "when": "always"},
                      {"from": "gate", "to": "done", "when": "pass"}],
        }
        task = self._task(wf)
        outcome = jobs.run_workflow(task, threading.Event())
        self.assertEqual(outcome, "已完成")
        self.assertEqual(active["peak"], 3)
        self.assertTrue(any(m.get("node_id") in ("r1", "r2", "r3") for m in task["messages"][1:]))
        self.assertEqual(task["workflowRun"]["status"], "已完成")

    def test_edit_card_diff_stats(self):
        task = {"messages": []}
        card = chat_cards.add_edit(task, "a.py", "print('a')\n", "print('b')\n")
        self.assertEqual(card["added"], 1)
        self.assertEqual(card["removed"], 1)
        self.assertIn("-print('a')", card["diff"])
        self.assertIn("+print('b')", card["diff"])
        self.assertEqual(task["events"][0]["type"], "edit")
        chat_cards.update(task, card["id"], status="applied")
        self.assertEqual(task["events"][0]["status"], "applied")


if __name__ == "__main__":
    unittest.main(verbosity=2)
