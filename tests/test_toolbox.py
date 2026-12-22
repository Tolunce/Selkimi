"""Tests for the local full-permission toolbox, tool loop and automatic skills."""
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

_TMP = tempfile.TemporaryDirectory(prefix="Seow-toolbox-test-")
os.environ["LOCALAPPDATA"] = _TMP.name
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import jobs  # noqa: E402
import resources  # noqa: E402
import toolbox  # noqa: E402
import workflows  # noqa: E402


class LocalToolboxTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="Seow-tools-work-")
        self.root = Path(self.tmp.name)
        self.old_audit = toolbox.AUDIT
        toolbox.AUDIT = self.root / "toolbox-audit.jsonl"
        self.task = {"id": "toolbox-test", "project": str(self.root), "events": []}

    def tearDown(self):
        toolbox.AUDIT = self.old_audit
        self.tmp.cleanup()

    def run_tool(self, name, args=None):
        res = toolbox.execute(name, args or {}, self.task, actor="测试")
        self.assertTrue(res["ok"], (name, res))
        return res

    def test_files_outside_project_and_chat_cards(self):
        other = tempfile.mkdtemp(prefix="Seow-tools-outside-")
        p = Path(other) / "nested" / "note.txt"
        # absolute path outside the task's project: proves there is no project fence
        r = self.run_tool("fs_write", {"path": str(p), "content": "alpha\nold line\n"})
        self.assertTrue(r["ok"])
        self.assertEqual(p.read_text(encoding="utf-8"), "alpha\nold line\n")
        read = self.run_tool("fs_read", {"path": str(p)})
        self.assertIn("1: alpha", read["output"])
        found = self.run_tool("fs_search", {"pattern": "old line", "path": other})
        self.assertIn("old line", found["output"])
        self.run_tool("fs_edit", {"path": str(p), "old": "old line", "new": "new line"})
        self.assertEqual(p.read_text(encoding="utf-8"), "alpha\nnew line\n")
        kinds = [(e["type"], e.get("status")) for e in self.task["events"]]
        self.assertIn(("edit", "applied"), kinds)
        self.assertTrue(any(e["type"] == "log" for e in self.task["events"]))
        self.assertGreaterEqual(len(toolbox.AUDIT.read_text(encoding="utf-8").splitlines()), 4)

    def test_process_and_runtime_tools(self):
        r = self.run_tool("run_python", {"code": "print('python-ok', 2+2)"})
        self.assertIn("python-ok 4", r["output"])
        self.assertIn("[exit code: 0]", r["output"])
        r = self.run_tool("run_powershell", {"command": "Write-Output 'powershell-ok'"})
        self.assertIn("powershell-ok", r["output"])
        r = self.run_tool("run_tool", {"name": "node", "args": ["-e", "console.log('node-ok')"]})
        self.assertIn("node-ok", r["output"])
        names = {x["name"] for x in toolbox.runtimes() if x["exists"]}
        self.assertTrue({"python", "node", "git", "ffmpeg"} <= names)

    def test_tool_call_parser(self):
        call = toolbox.parse_tool_call('<<TOOL_CALL>>{"name":"fs_read","arguments":{"path":"a.txt"}}<<END>>')
        self.assertEqual(call, ("fs_read", {"path": "a.txt"}))
        self.assertEqual(toolbox.parse_tool_call('```json\n{"name":"fs_list","args":{}}\n```')[0], "fs_list")
        # Normal structured replies must not be mistaken for tool calls.
        self.assertIsNone(toolbox.parse_tool_call('{"pass": true, "comment": "ok"}'))
        self.assertIsNone(toolbox.parse_tool_call("最终回答"))

    def test_native_dsml_tool_call_is_recognised(self):
        # The exact markup that DeepSeek emitted on the "帮我整理我的桌面 → 干吧"
        # message before it was recognised; it must not be shown as a final answer.
        text = ('<｜｜DSML｜｜ calls>\n<｜｜DSML｜｜ invoke name="run_powershell">\n'
                '<｜｜DSML｜｜ parameter name="command" string="true">Write-Output "hello"</｜｜DSML｜｜ parameter>\n'
                '<｜｜DSML｜｜ parameter name="timeout_sec" string="false">12</｜｜DSML｜｜ parameter>\n'
                '</｜｜DSML｜｜ invoke>\n</｜｜DSML｜｜ calls>')
        calls = toolbox.parse_tool_calls(text)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], "run_powershell")
        self.assertEqual(calls[0][1]["command"], 'Write-Output "hello"')
        self.assertEqual(calls[0][1]["timeout_sec"], 12)
        multi = text.replace("</｜｜DSML｜｜ invoke>",
                             '</｜｜DSML｜｜ invoke>\n<｜｜DSML｜｜ invoke name="fs_list"><｜｜DSML｜｜ parameter name="path" string="true">.</｜｜DSML｜｜ parameter></｜｜DSML｜｜ invoke>')
        self.assertEqual([c[0] for c in toolbox.parse_tool_calls(multi)], ["run_powershell", "fs_list"])
        self.assertTrue(toolbox.is_tool_wire_output(text))

    def test_hybrid_tool_call_with_orphan_dsml_closers_is_parsed_once(self):
        # Exact failure from the desktop literature task: complete marker JSON,
        # missing <<END>>, then native DSML closing tags left over from the model.
        raw = ('<<TOOL_CALL>>{"name":"run_python","arguments":{"code":"print(1)\\n"}}'
               '</｜｜DSML｜｜ parameter>\n</｜｜DSML｜｜ invoke>\n</｜｜DSML｜｜ calls>')
        calls = toolbox.parse_tool_calls(raw)
        self.assertEqual(calls, [("run_python", {"code": "print(1)\n"})])
        self.assertTrue(toolbox.is_tool_wire_output(raw))
        # A marker mentioned inside prose is not an executable whole-reply call.
        self.assertFalse(toolbox.is_tool_wire_output("下面只是示例，不要执行：" + raw))
        # Canonical multiple calls and native DSML remain accepted.
        self.assertTrue(toolbox.is_tool_wire_output(
            '<<TOOL_CALL>>{"name":"fs_list","arguments":{}}<<END>>\n'
            '<<TOOL_CALL>>{"name":"fs_read","arguments":{"path":"a.txt"}}<<END>>'))
        self.assertFalse(toolbox.is_tool_wire_output(
            '<<TOOL_CALL>>{"name":"fs_list","arguments":{}}<<END>> 请再检查。'))
        self.assertTrue(toolbox.is_tool_wire_output('<<TOOL_CALL>>{"name":"fs_list","arguments":{}}'))

    def test_native_dsml_call_executes_in_agent_loop(self):
        emitted = []
        calls = []
        def invoke(prompt, sink):
            calls.append(prompt)
            if len(calls) == 1:
                dsml = ('<｜｜DSML｜｜ calls><｜｜DSML｜｜ invoke name="fs_list">'
                        '<｜｜DSML｜｜ parameter name="path" string="true">.</｜｜DSML｜｜ parameter>'
                        '</｜｜DSML｜｜ invoke></｜｜DSML｜｜ calls>')
                sink(dsml)
                self.assertEqual(emitted, [])  # held because it starts with '<'
                return dsml, {"totalTokens": 1}
            self.assertIn("--- 工具结果 ---", prompt)
            sink("已看到目录。")
            return "已看到目录。", {"totalTokens": 2}
        text, _usage = toolbox.agent_loop(self.task, "看看目录", invoke, threading.Event(), stream=emitted.append)
        self.assertEqual(text, "已看到目录。")
        self.assertEqual("".join(emitted), "已看到目录。")
        self.assertTrue(any(e.get("tool") == "fs_list" for e in self.task["events"]))

    def test_agent_loop_executes_and_feeds_result_back(self):
        prompts = []

        def invoke(prompt, sink):
            prompts.append(prompt)
            if len(prompts) == 1:
                call = {"name": "fs_write", "arguments": {"path": "made-by-agent.txt", "content": "tool output"}}
                return "先记下来。\n<<TOOL_CALL>>" + json.dumps(call, ensure_ascii=False) + "<<END>>", {"totalTokens": 10}
            self.assertIn("--- 工具结果 ---", prompt)
            return "已经写入文件。", {"totalTokens": 20}

        text, usage = toolbox.agent_loop(self.task, "写一个文件", invoke, threading.Event(), actor="测试模型")
        self.assertEqual(text, "已经写入文件。")
        self.assertEqual(usage["totalTokens"], 30)
        self.assertEqual(len(prompts), 2)
        self.assertIn("本地工具箱", prompts[0])
        self.assertEqual((self.root / "made-by-agent.txt").read_text(encoding="utf-8"), "tool output")
        self.assertTrue(any(e["type"] == "edit" for e in self.task["events"]))

    def test_unknown_tool_is_reported_not_executed(self):
        def invoke(prompt, sink):
            if "--- 工具结果 ---" in prompt:
                return "工具不存在。", {"totalTokens": 2}
            return '<<TOOL_CALL>>{"name":"no_such_tool","arguments":{}}<<END>>', {"totalTokens": 1}

        text, _usage = toolbox.agent_loop(self.task, "随便", invoke, threading.Event())
        self.assertIn("工具不存在", text)
        self.assertTrue(any(e["type"] == "log" and e["status"] == "error" for e in self.task["events"]))

    def test_agent_loop_streams_normal_answer_while_invoke_is_running(self):
        emitted = []

        def invoke(prompt, sink):
            sink("第一段")
            self.assertEqual(emitted, ["第一段"])  # already visible before the invocation returns
            sink("，第二段")
            return "第一段，第二段", {"totalTokens": 4}

        text, usage = toolbox.agent_loop(self.task, "写一句话", invoke, threading.Event(), stream=emitted.append)
        self.assertEqual("".join(emitted), text)
        self.assertEqual(usage["totalTokens"], 4)

    def test_agent_loop_does_not_stream_tool_call_marker(self):
        emitted = []
        resets = []
        rounds = []

        def invoke(prompt, sink):
            rounds.append(1)
            if len(rounds) == 1:
                call = {"name": "fs_list", "arguments": {"path": "."}}
                sink("<<TOOL_")
                sink("CALL>>" + json.dumps(call) + "<<END>>")
                self.assertEqual(emitted, [])  # protocol marker is held back
                return '<<TOOL_CALL>>' + json.dumps(call) + "<<END>>", {"totalTokens": 1}
            sink("最终答复")
            return "最终答复", {"totalTokens": 2}

        text, usage = toolbox.agent_loop(self.task, "列目录", invoke, threading.Event(),
                                         stream=emitted.append, reset=lambda: (resets.append(1), emitted.clear()))
        self.assertEqual(text, "最终答复")
        self.assertEqual("".join(emitted), "最终答复")
        self.assertTrue(resets)
        self.assertEqual(usage["totalTokens"], 3)

    def test_agent_loop_hides_midstream_tool_marker_and_resets_prose(self):
        emitted = []

        def invoke(prompt, sink):
            if "--- 工具结果 ---" not in prompt:
                sink("我先检查一下。")
                sink("<<TOOL_CALL>>")
                sink('{"name":"fs_list","arguments":{}}<<END>>')
                return '我先检查一下。<<TOOL_CALL>>{"name":"fs_list","arguments":{}}<<END>>', {"totalTokens": 1}
            sink("检查完成。")
            return "检查完成。", {"totalTokens": 2}

        text, _usage = toolbox.agent_loop(self.task, "检查", invoke, threading.Event(),
                                          stream=emitted.append, reset=lambda: emitted.clear())
        self.assertEqual(text, "检查完成。")
        self.assertEqual("".join(emitted), "检查完成。")

    def test_automatic_skills_and_on_demand_tools(self):
        resources.scan()
        hits = resources.auto_skills("请把这份 PPTX PowerPoint 演示文稿转成幻灯片", 3)
        self.assertTrue(hits)
        self.assertTrue(any("ppt" in h["name"].lower() or "slide" in h["name"].lower() or "power" in h["name"].lower() for h in hits))
        search = self.run_tool("skill_search", {"query": "Multisim", "limit": 5})
        self.assertIn("multisimforge", search["output"].lower())
        loaded = self.run_tool("skill_load", {"name": "multisimforge"})
        self.assertIn("multisimforge", loaded["output"].lower())

    def test_workflow_child_agent_gets_the_toolbox(self):
        wf = workflows.builtin_pair()
        wf["id"] = "toolbox-workflow"
        (self.root / "evidence.txt").write_text("evidence-42", encoding="utf-8")
        prompts = []

        old_save, old_gpt, old_ds = jobs.save, jobs.E.gpt, jobs.E.ds

        def fake_gpt(prompt, stream, cancel, selected="", **kwargs):
            prompts.append(("GPT", prompt))
            if "拆解" in prompt:
                return "1. 读取 evidence.txt。", {"model": "stub-gpt", "totalTokens": 3, "effort": kwargs.get("effort")}
            return "最终答复：读到了 evidence-42。", {"model": "stub-gpt", "totalTokens": 4}

        def fake_ds(prompt, stream, cancel, effort="low", selected="deepseek-flash"):
            prompts.append(("DS", prompt))
            if "--- 工具结果 ---" in prompt:
                self.assertIn("evidence-42", prompt)
                return "最终答复：evidence-42。", {"model": "stub-ds", "totalTokens": 3}
            call = {"name": "fs_read", "arguments": {"path": "evidence.txt"}}
            return '<<TOOL_CALL>>' + json.dumps(call) + '<<END>>', {"model": "stub-ds", "totalTokens": 2}

        try:
            jobs.save = lambda task: None
            jobs.E.gpt, jobs.E.ds = fake_gpt, fake_ds
            task = {"id": "toolbox-wf-tmp", "rootIdentity":jobs.G.identity(self.root), "status": "进行中", "project": str(self.root),
                    "messages": [{"who": "我", "text": "读证据并总结", "at": 1}], "steps": [], "events": [],
                    "workflowRun": {"id": wf["id"], "name": wf["name"], "tier": wf["tier"], "definition": wf}}
            outcome = jobs.run_workflow(task, threading.Event())
        finally:
            jobs.save, jobs.E.gpt, jobs.E.ds = old_save, old_gpt, old_ds
        self.assertEqual(outcome, "已完成")
        self.assertTrue(any("--- 工具结果 ---" in p and "evidence-42" in p for who, p in prompts if who == "DS"))
        self.assertTrue(any(e.get("type") == "log" and e.get("tool") == "fs_read" for e in task["events"]))

    def test_context_injects_auto_skills_without_manual_selection(self):
        resources.scan()
        task = {"messages": [{"who": "我", "text": "请把这份 PowerPoint PPTX 转成幻灯片", "at": 1}],
                "skills": [], "steps": []}
        ctx = jobs.context(task, "team")
        self.assertTrue(task.get("autoSkills"))
        self.assertIn("系统自动匹配", ctx)


if __name__ == "__main__":
    unittest.main(verbosity=2)
