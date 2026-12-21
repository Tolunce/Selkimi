"""Offline tests for the long-horizon context runtime, workflow and memory."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path

_TMP = tempfile.TemporaryDirectory(prefix="Selkimi-long-horizon-test-")
os.environ["LOCALAPPDATA"] = _TMP.name  # keep tests away from live DualDeskData
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import chat_cards  # noqa: E402
import jobs  # noqa: E402
import longterm  # noqa: E402
import resources  # noqa: E402
import toolbox  # noqa: E402
import workflows  # noqa: E402


def new_task(project=""):
    return {"id": "lh-test-" + uuid.uuid4().hex[:10], "project": project, "events": []}


def work_output(verified, next_step="继续下一步", extra="", status="完成"):
    return (
        "已在本轮实际执行并整理结果。" + extra +
        "\n\n【交接回执】\n"
        "状态：" + status + "\n"
        "产物：artifact.txt\n"
        "已核实：" + verified + "\n"
        "风险与未决：暂无\n"
        "下一步：" + next_step + "\n"
        "验收自检：与任务契约逐项核对\n"
    )


class ReceiptAndCompressionTests(unittest.TestCase):
    def test_parse_receipt_line_oriented(self):
        text = (
            "普通正文，不应被当成回执。\n【交接回执】\n状态：完成\n"
            "产物：a.py；tests/test_a.py 通过\n已核实：运行 pytest，3 passed\n"
            "风险与未决：无\n下一步：补充文档\n验收自检：C1/C2 通过\n[PASS]"
        )
        receipt = longterm.parse_receipt(text)
        self.assertEqual(receipt["status"], "完成")
        self.assertIn("a.py", receipt["artifacts"])
        self.assertIn("pytest", receipt["verified"])
        self.assertEqual(receipt["next"], "补充文档")
        self.assertEqual(longterm.parse_receipt("没有回执的最终回答"), {})
        alternate = "正文\n## 交接回执\n- **状态**：部分完成\n- **下一步**：重跑检查\n"
        self.assertEqual(longterm.parse_receipt(alternate)["status"], "部分完成")

    def test_incremental_anchor_compression_and_gate_promotion(self):
        task = new_task(tempfile.mkdtemp(prefix="Selkimi-lh-proj-"))
        wf = workflows.builtin_long_horizon()
        run = longterm.create_run(task, "长程测试任务：完成一个可验证的交付", wf)
        run.write_brief("# 任务契约\n## 成功谓词\n存在已运行测试的产物。")
        run.record_output({"id": "brief", "title": "立项", "role": "GPT"}, 1,
                          "# 任务契约\n## 成功谓词\n存在已运行测试的产物。", is_brief=True)
        run.threshold = 500
        large = work_output("第一轮测试通过，日志号 EVID-ONE", extra="\n" + "A" * 700)
        run.record_output({"id": "work", "title": "执行", "role": "DS"}, 1, large,
                          events=[{"type": "edit", "path": "artifact.txt", "status": "applied", "added": 2, "removed": 0}])
        self.assertTrue(run.should_compress())
        first = run.checkpoint("threshold")
        self.assertEqual(first["n"], 1)
        self.assertEqual(run.meta["pendingChars"], 0)
        self.assertEqual(run.meta["compressionCycles"], 1)
        # Raw output is kept in full and referenced from the summary.
        timeline = run.timeline()
        raw_file = run.dir / timeline[1]["file"]
        self.assertIn("A" * 700, raw_file.read_text(encoding="utf-8"))
        handoff = (run.dir / "handoff.md").read_text(encoding="utf-8")
        self.assertIn("待审计进展", handoff)
        self.assertIn("第一轮测试通过", handoff)
        self.assertIn("已核实进展", handoff)
        self.assertNotIn("- R1 执行: 第一轮测试通过", handoff.split("## 已核实进展", 1)[1].split("##", 1)[0])
        self.assertEqual(len(run.ledger()), 0)

        # A failed gate never promotes self-reported checks; it records the blocking finding.
        run.note_gate("fail", "测试失败，缺少证据。\n[REVISE]", 1)
        self.assertFalse(any("第一轮测试通过" in x for x in run.summary["sections"]["verified"]))
        self.assertEqual(run.summary["sections"]["pending"], [])
        self.assertTrue(any("审计阻断" in x for x in run.summary["sections"]["risks"]))
        self.assertEqual(run.ledger()[-1]["status"], "rejected")

        second = work_output("修正后测试 4 passed，日志 EVID-TWO", next_step="交付最终结果")
        run.record_output({"id": "work", "title": "执行", "role": "DS"}, 2, second)
        run.record_output({"id": "audit", "title": "审计", "role": "GPT"}, 2,
                          "证据已复核。\n[PASS]")
        run.note_gate("pass", "证据已复核。\n[PASS]", 2)
        sections = run.summary["sections"]
        self.assertTrue(any("EVID-TWO" in x for x in sections["verified"]))
        # The failed round's risk is anchored as closed after the passing audit.
        self.assertEqual(sections["risks"], [])
        self.assertTrue(any("审计阻断" in x for x in sections["closed"]))
        self.assertGreaterEqual(run.meta["compressionCycles"], 2)
        self.assertEqual(run.ledger()[-1]["status"], "verified")

        # A later compression only folds new outputs; it must not lose old verified items.
        run.record_output({"id": "extra", "title": "补充", "role": "DS"}, 3,
                          work_output("额外复核 PASS-ANCHOR", next_step="清点"))
        run.checkpoint("gate")
        after = run.summary["sections"]
        self.assertTrue(any("EVID-TWO" in x for x in after["verified"]))
        self.assertTrue(any("PASS-ANCHOR" in x for x in after["pending"]))
        self.assertEqual(run.meta["fileArtifacts"][0]["path"], "artifact.txt")

        # Completion writes an active long-term result and dismisses an old blocker.
        summary = run.finish("已完成")
        self.assertEqual(summary["status"], "completed")
        # Unaudited output is never silently promoted at finish.
        self.assertTrue(any("PASS-ANCHOR" in x for x in run.summary["sections"]["pending"]))
        self.assertFalse(any("PASS-ANCHOR" in x for x in run.summary["sections"]["verified"]))
        info = longterm.info(task, run.run_id)
        self.assertEqual(info["summary"]["status"], "completed")
        self.assertIn("已核实进展", info["handoff"])
        self.assertEqual(info["workers"][1]["node"], "执行")
        self.assertTrue(info["workers"][1]["receiptValid"])
        hits = longterm.active_memories(task, 20)
        self.assertTrue(any(h["kind"] == "result" for h in hits))
        self.assertTrue(any(h["kind"] == "status" and "已解决" in h["text"] for h in hits))

    def test_context_budget_and_filesystem_offload(self):
        task = new_task(tempfile.mkdtemp(prefix="Selkimi-lh-budget-"))
        wf = workflows.builtin_long_horizon()
        run = longterm.create_run(task, "需要长程执行的任务。BRIEF-TASK-DETAIL", wf)
        run.write_brief("# 契约\n成功谓词：ACTUAL-DELIVERABLE。")
        huge = work_output("当前摘要保留", extra="\nSTART-" + "X" * 60000 + "-MID-LEAK\nEND")
        run.record_output({"id": "work", "title": "执行", "role": "DS"}, 1, huge)
        run.checkpoint("threshold")
        pack = run.context_pack(task, {"id": "audit", "title": "审计", "role": "GPT"},
                                "用户原始任务", upstream=work_output("当前候选"),
                                feedback="", round_no=2)
        self.assertLessEqual(len(pack), longterm.CONTEXT_CHAR_BUDGET)
        self.assertIn("任务契约", pack)
        self.assertIn("锚定交接摘要", pack)
        self.assertNotIn("-MID-LEAK", pack)
        self.assertIn("按需读取", pack)
        raw = run.dir / run.timeline()[0]["file"]
        self.assertIn("-MID-LEAK", raw.read_text(encoding="utf-8"))
        self.assertGreater(len(raw.read_text(encoding="utf-8")), 60000)
        self.assertEqual(run.meta["lastContextChars"], len(pack))
        self.assertGreater(run.meta["compressionCycles"], 0)


class MemoryAndToolTests(unittest.TestCase):
    def test_memory_supersede_scope_and_temporal_validity(self):
        project = tempfile.mkdtemp(prefix="Selkimi-lh-mem-")
        first = new_task(project)
        second = new_task(project)
        other_project = new_task(tempfile.mkdtemp(prefix="Selkimi-lh-other-"))
        old = longterm.memory_write(first, "金额统一按人民币记录", kind="decision", key="currency", scope="project")
        new = longterm.memory_write(second, "金额统一按美元记录", kind="decision", key="currency", scope="project")
        rows = longterm._load_memories()
        old_row = next(row for row in rows if row["id"] == old["id"])
        self.assertTrue(old_row["validUntil"])
        self.assertEqual(old_row["supersededBy"], new["id"])
        hits = longterm.memory_search(second, "金额 币种 人民币 美元", 10)
        self.assertTrue(any("美元" in h["text"] for h in hits))
        self.assertFalse(any("人民币" in h["text"] for h in hits))
        self.assertEqual(longterm.memory_search(other_project, "金额 币种 美元", 10), [])
        longterm.memory_write(first, "只在这个任务内有效的临时偏好", key="only-task", scope="task")
        self.assertFalse(any("临时偏好" in h["text"] for h in longterm.memory_search(second, "临时偏好", 10)))
        self.assertTrue(any("临时偏好" in h["text"] for h in longterm.memory_search(first, "临时偏好", 10)))

    def test_toolbox_long_memory_and_context_tools(self):
        project = tempfile.mkdtemp(prefix="Selkimi-lh-tools-")
        task = new_task(project)
        old_audit = toolbox.AUDIT
        toolbox.AUDIT = Path(project) / "audit.jsonl"
        try:
            wrote = toolbox.execute("lh_memory_write", {"text": "验证结果必须引用实际命令输出", "kind": "decision", "key": "evidence-rule"}, task, actor="测试")
            self.assertTrue(wrote["ok"], wrote)
            found = toolbox.execute("lh_memory_search", {"query": "验证结果 命令输出 证据", "limit": 4}, task, actor="测试")
            self.assertTrue(found["ok"], found)
            self.assertIn("实际命令输出", found["output"])
            run = longterm.create_run(task, "测试长程工具", workflows.builtin_long_horizon())
            run.write_brief("# 契约\n工具测试")
            run.record_output({"id": "work", "title": "执行", "role": "DS"}, 1, work_output("工具可读的进展"))
            run.note_gate("pass", "通过\n[PASS]", 1)
            task["longHorizon"] = run.finish("已完成")
            ctx = toolbox.execute("lh_context", {}, task, actor="测试")
            self.assertTrue(ctx["ok"], ctx)
            self.assertIn("已核实进展", ctx["output"])
            self.assertIn("工具可读的进展", ctx["output"])
        finally:
            toolbox.AUDIT = old_audit


class WorkflowRuntimeTests(unittest.TestCase):
    def setUp(self):
        self._save = jobs.save
        self._gpt, self._ds = jobs.E.gpt, jobs.E.ds
        self._auto = jobs.R.auto_skills
        self._threshold = longterm.COMPRESS_THRESHOLD
        jobs.save = lambda task: None
        jobs.R.auto_skills = lambda user, limit=3: []

    def tearDown(self):
        jobs.save = self._save
        jobs.E.gpt, jobs.E.ds = self._gpt, self._ds
        jobs.R.auto_skills = self._auto
        longterm.COMPRESS_THRESHOLD = self._threshold

    def _task(self, wf, project, text):
        return {"id": "lh-run-" + uuid.uuid4().hex[:10], "project": project, "status": "进行中",
                "messages": [{"who": "我", "text": text, "at": 1}], "steps": [], "events": [],
                "workflowRun": {"id": wf["id"], "name": wf["name"], "tier": "advanced", "definition": wf}}

    def test_long_horizon_workflow_reviews_compresses_and_completes(self):
        longterm.COMPRESS_THRESHOLD = 500
        project = tempfile.mkdtemp(prefix="Selkimi-lh-flow-")
        task = self._task(workflows.builtin_long_horizon(), project, "完成一个有证据的长程测试任务")
        state = {"gpt": 0, "ds": 0, "audits": 0, "work_prompts": [], "brief_prompts": []}

        def fake_gpt(prompt, stream, cancel, selected="", **kwargs):
            state["gpt"] += 1
            if "你是长程任务的立项者" in prompt:
                state["brief_prompts"].append(prompt)
                text = "# 任务契约\n## 成功谓词\n产物存在且检查通过。\n## 验收检查\nC1 运行检查并贴输出。\n[REVISE] 不是这里需要的结论。"
            elif "你是独立验收审计者" in prompt:
                state["audits"] += 1
                text = "未通过：测试证据缺失。\n[REVISE]" if state["audits"] == 1 else "证据核验通过。\n[PASS]"
            else:
                text = "最终交付：已完成并附上证据。"
            stream(text)
            return text, {"model": "stub-gpt", "totalTokens": 9, "effort": kwargs.get("effort")}

        def fake_ds(prompt, stream, cancel, effort="low", selected="deepseek-flash"):
            state["ds"] += 1
            state["work_prompts"].append(prompt)
            if state["ds"] == 1:
                # Simulate a real local fs_write card being emitted while this node runs.
                (Path(project) / "artifact.txt").write_text("real evidence\n", encoding="utf-8")
                chat_cards.add_edit(task, str(Path(project) / "artifact.txt"), None, "real evidence\n", status="applied")
                text = work_output("第一轮尝试：已写入 artifact.txt，尚未通过验收", "按审计意见修复", extra="\n" + "Y" * 1400)
            else:
                text = work_output("第二轮：artifact.txt 存在且检查通过", "可以交付")
            stream(text)
            return text, {"model": "stub-ds", "totalTokens": 8, "effort": effort}

        jobs.E.gpt, jobs.E.ds = fake_gpt, fake_ds
        outcome = jobs.run_workflow(task, threading.Event())
        self.assertEqual(outcome, "已完成")
        self.assertEqual(state["audits"], 2)
        self.assertEqual(state["ds"], 2)
        summary = task["longHorizon"]
        self.assertEqual(summary["status"], "completed")
        self.assertEqual(summary["outputs"], 6)  # brief, work, audit, work, audit, final
        self.assertGreaterEqual(summary["compressionCycles"], 2)
        self.assertEqual(summary["ledgerEntries"], 2)
        self.assertTrue(summary["briefReady"])
        self.assertFalse(task["workflowRun"].get("longHorizon", False))
        # The second worker gets bounded feedback, not the entire first raw output.
        second = state["work_prompts"][1]
        self.assertIn("阻断性反馈", second)
        self.assertIn("测试证据缺失", second)
        self.assertNotIn("Y" * 100, second)
        self.assertIn("任务契约", second)
        self.assertGreaterEqual(len(task["events"]), 1)
        run = longterm.load_run(task["id"], summary["runId"])
        self.assertTrue((run.dir / "brief.md").is_file())
        self.assertTrue((run.dir / "handoff.md").is_file())
        info = longterm.info(task)
        self.assertIn("artifact.txt", [a["path"].replace("\\", "/").split("/")[-1] for a in info["artifacts"]])
        self.assertTrue(any(w["receiptValid"] for w in info["workers"] if w["node_id"] == "work"))
        self.assertGreaterEqual(len(info["memory"]), 1)
        # A pass only reaches the verified section after gate promotion.
        self.assertTrue(any("第二轮" in x for x in run.summary["sections"]["verified"]))
        self.assertFalse(any("第一轮尝试" in x for x in run.summary["sections"]["verified"]))
        self.assertEqual(task["messages"][1]["who"], "GPT")
        self.assertEqual(task["messages"][-1]["persona"], "⑤ 收尾 · 交付与证据")

    def test_pause_final_line_stops_without_final_and_records_blocker(self):
        project = tempfile.mkdtemp(prefix="Selkimi-lh-pause-")
        task = self._task(workflows.builtin_long_horizon(), project, "需要用户材料的长程任务")
        state = {"gpt": 0, "ds": 0}

        def fake_gpt(prompt, stream, cancel, selected="", **kwargs):
            state["gpt"] += 1
            if "你是长程任务的立项者" in prompt:
                text = "# 任务契约\n停顿条件：缺少用户访问权限。"
            elif "你是独立验收审计者" in prompt:
                text = "缺少用户提供的访问口令，无法验证。\n[PAUSE] 缺少用户访问口令"
            else:
                raise AssertionError("pause 后不应进入收尾节点")
            stream(text)
            return text, {"model": "stub-gpt", "totalTokens": 3, "effort": kwargs.get("effort")}

        def fake_ds(prompt, stream, cancel, effort="low", selected="deepseek-flash"):
            state["ds"] += 1
            text = work_output("暂无", "等待访问口令", status="暂停")
            stream(text)
            return text, {"model": "stub-ds", "totalTokens": 2, "effort": effort}

        jobs.E.gpt, jobs.E.ds = fake_gpt, fake_ds
        outcome = jobs.run_workflow(task, threading.Event())
        self.assertEqual(outcome, "目标等待")
        self.assertEqual(task["workflowRun"]["status"], "目标等待")
        self.assertEqual(task["longHorizon"]["status"], "paused")
        self.assertIn("缺少用户访问口令", task["error"])
        self.assertEqual(state, {"gpt": 2, "ds": 1})
        self.assertEqual(task["messages"][-1]["who"], "GPT")
        run = longterm.load_run(task["id"], task["longHorizon"]["runId"])
        self.assertEqual(run.ledger()[-1]["status"], "paused")
        self.assertTrue(any(h["kind"] == "blocker" and "访问口令" in h["text"]
                            for h in longterm.memory_search(task, "访问口令 暂停", 10)))

    def test_max_rounds_records_rejected_gate_and_needs_revision(self):
        project = tempfile.mkdtemp(prefix="Selkimi-lh-max-")
        wf = workflows.builtin_long_horizon()
        wf["max_rounds"] = 2
        task = self._task(wf, project, "始终无法通过验收的任务")
        state = {"ds": 0}

        def fake_gpt(prompt, stream, cancel, selected="", **kwargs):
            if "你是长程任务的立项者" in prompt:
                text = "# 契约\n通过谓词：真实检查通过。"
            elif "你是独立验收审计者" in prompt:
                text = "检查仍失败，缺真实输出。\n[REVISE]"
            else:
                raise AssertionError("未通过时不应进入收尾")
            stream(text)
            return text, {"model": "stub-gpt", "totalTokens": 4, "effort": kwargs.get("effort")}

        def fake_ds(prompt, stream, cancel, effort="low", selected="deepseek-flash"):
            state["ds"] += 1
            text = work_output("自报通过但没有审计认可", "重试")
            stream(text)
            return text, {"model": "stub-ds", "totalTokens": 3, "effort": effort}

        jobs.E.gpt, jobs.E.ds = fake_gpt, fake_ds
        outcome = jobs.run_workflow(task, threading.Event())
        self.assertEqual(outcome, "需修改")
        self.assertEqual(state["ds"], 2)
        self.assertEqual(task["longHorizon"]["status"], "needs_revision")
        run = longterm.load_run(task["id"], task["longHorizon"]["runId"])
        self.assertEqual([row["status"] for row in run.ledger()], ["rejected", "rejected"])
        self.assertEqual(run.summary["sections"]["verified"], [])
        self.assertTrue(any("尚未通过验收" in h["text"] for h in longterm.memory_search(task, "验收 任务 通过", 10)))

    def test_gpt_nodes_use_existing_ds_takeover_when_quota_is_exhausted(self):
        project = tempfile.mkdtemp(prefix="Selkimi-lh-takeover-")
        task = self._task(workflows.builtin_long_horizon(), project, "GPT 额度不可用时仍能完成的长程任务")
        old_metrics = dict(jobs.R.metrics)
        jobs.R.metrics["limits"] = [{"usedPercent": 100, "resetsAt": time.time() + 300}]
        jobs.R.metrics["qtime"] = time.time()
        state = {"gpt": 0, "ds": 0}

        def fake_gpt(*args, **kwargs):
            state["gpt"] += 1
            raise AssertionError("GPT 已被标记为额度耗尽，不应再调用")

        def fake_ds(prompt, stream, cancel, effort="low", selected="deepseek-flash"):
            state["ds"] += 1
            if "你是长程任务的立项者" in prompt:
                text = "# 任务契约\n## 成功谓词\n有可核对的产物和检查输出。"
            elif "你是独立验收审计者" in prompt:
                text = "已核对交付与证据。\n[PASS]"
            elif "你是长程任务的收尾者" in prompt:
                text = "DS 接管完成交付。"
            else:
                text = work_output("DS 执行了检查并留下记录", "交付")
            stream(text)
            return text, {"model": "stub-ds", "totalTokens": 2, "effort": effort}

        try:
            jobs.E.gpt, jobs.E.ds = fake_gpt, fake_ds
            outcome = jobs.run_workflow(task, threading.Event())
        finally:
            jobs.R.metrics.clear()
            jobs.R.metrics.update(old_metrics)
        self.assertEqual(outcome, "已完成")
        self.assertEqual(state["gpt"], 0)
        self.assertGreaterEqual(state["ds"], 4)
        self.assertIn("DS", str(task.get("takeover")))
        self.assertEqual(task["longHorizon"]["status"], "completed")
        self.assertTrue(all(m["who"] == "DS" for m in task["messages"][1:]))
        self.assertTrue(any("收尾" in str(m.get("persona")) and m["who"] == "DS" for m in task["messages"]))
        info = longterm.info(task)
        self.assertFalse(info["workers"][0]["receiptValid"])  # brief is not a worker receipt
        self.assertTrue(all(w["role"] == "DS" for w in info["workers"]))


class DefinitionsAndBundleTests(unittest.TestCase):
    def test_normalize_and_legacy_store_upgrade_is_one_time(self):
        wf = workflows.normalize(workflows.builtin_long_horizon())
        self.assertTrue(wf["longHorizon"])
        self.assertEqual(wf["briefNode"], "brief")
        any_agent = workflows.normalize({"longHorizon": True, "briefNode": "missing",
                                         "nodes": [{"id": "a", "type": "agent", "role": "DS", "prompt": "x"}]})
        self.assertEqual(any_agent["briefNode"], "a")
        self.assertEqual(workflows.normalize({"longHorizon": False, "briefNode": "a",
                                             "nodes": [{"id": "a", "type": "agent", "role": "DS", "prompt": "x"}]})["briefNode"], "")
        old_db = workflows.DB
        tmp = tempfile.TemporaryDirectory(prefix="Selkimi-lh-store-")
        try:
            workflows.DB = Path(tmp.name) / "workflows.json"
            legacy = [workflows.builtin_review_loop(), workflows.builtin_pair()]
            workflows.DB.write_text(json.dumps(legacy, ensure_ascii=False), encoding="utf-8")
            ids = [x["id"] for x in workflows.load_all()]
            self.assertEqual(ids, ["builtin-review-loop", "builtin-quick-pair", "builtin-agent-teams", "builtin-long-horizon", "builtin-research"])
            self.assertTrue(workflows.delete("builtin-long-horizon"))
            self.assertEqual([x["id"] for x in workflows.load_all()], ["builtin-review-loop", "builtin-quick-pair", "builtin-agent-teams", "builtin-research"])
            # Deleting an old built-in in a legacy store is not undone by migration.
            workflows.DB.write_text(json.dumps([workflows.builtin_pair()], ensure_ascii=False), encoding="utf-8")
            ids = [x["id"] for x in workflows.load_all()]
            self.assertNotIn("builtin-review-loop", ids)
            self.assertIn("builtin-long-horizon", ids)
        finally:
            workflows.DB = old_db
            tmp.cleanup()

    def test_workflow_pause_parsing(self):
        self.assertEqual(workflows.workflow_pause("正文\n[PAUSE] 缺访问口令"), "缺访问口令")
        self.assertEqual(workflows.workflow_pause("`[WAIT] 等待用户确认`"), "等待用户确认")
        self.assertIsNone(workflows.workflow_pause("正文 [PAUSE] 出现在句子里"))
        self.assertIsNone(workflows.workflow_pause("通过\n[PASS]"))
        self.assertFalse(workflows.workflow_passed("未通过\n[REVISE]"))

    def test_bundled_four_skills_install_with_references(self):
        resources.scan()
        names = {s["name"]: s for s in resources.skills.values()}
        for name in ("long-horizon-prompting", "context-compression", "memory-systems", "filesystem-context"):
            self.assertIn(name, names)
            skill = names[name]
            self.assertTrue(Path(skill["path"]).is_file())
            self.assertIn(name, resources.content(skill["id"]).lower())
            # Scripts/references sit beside SKILL.md for on-demand reading.
            self.assertTrue((Path(skill["path"]).parent / "references").is_dir())
        self.assertEqual(sum(1 for n in names if n == "long-horizon-prompting"), 1)
        hits = {h["name"] for h in resources.search_skills("长期任务 验收条件 交接契约 上下文压缩 记忆 文件系统", 10)}
        self.assertTrue({"long-horizon-prompting", "context-compression", "memory-systems"} <= hits)
        self.assertIn("filesystem-context", {h["name"] for h in resources.search_skills("文件系统 上下文 工具输出 留存", 8)})


if __name__ == "__main__":
    unittest.main(verbosity=2)
