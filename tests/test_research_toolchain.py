"""Isolated tests for the stage-scoped research toolchain and real tool loop."""
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

_SANDBOX = tempfile.TemporaryDirectory()
os.environ.setdefault("LOCALAPPDATA", _SANDBOX.name)
BASE = Path(__file__).resolve().parents[1]
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import group_tools as G
import jobs as J
import research as lab
from research import library, packs, toolkit, workflow
import resources as R
import workflows as W


class ResearchToolchainTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.root = self.folder / "study"
        self.root.mkdir()
        self.raw = "组,温度\n甲,3\n甲,5\n乙,7\n乙,0\n乙,NA\n".encode("utf-8")
        (self.root / "data.csv").write_bytes(self.raw)
        self.t = dict(id=uuid.uuid4().hex, turn=uuid.uuid4().hex, messages=[], events=[],
                      steps=[], skills=[], allSkills=True, project=str(self.root), allowEdits=True,
                      rootIdentity=G.identity(self.root), groupFlow=W.builtin_research())
        self.ev = threading.Event()
        for m in (patch.object(J, "save"), patch.object(R, "DATA", self.folder / "db"),
                  patch.object(J.takeover, "exhausted", return_value=False)):
            m.start()
            self.addCleanup(m.stop)

    def prepare(self, **options):
        cfg = lab.configure(options, "比较两组温度", self.root)
        wf = self.t["groupFlow"]
        self.t.update(workflowRun=dict(id=wf["id"], name=wf["name"], definition=wf, research=cfg))
        self.t["messages"].append(dict(who="我", text=cfg["topic"], turn=self.t["turn"]))
        return cfg

    def latest(self):
        return lab.directory(self.t, self.t["researchRuns"][-1]["id"])

    def session(self, **options):
        self.prepare(**options)
        session = lab.Run(self.t, self.ev)
        session.prepare()
        return session

    def test_registry_is_stage_scoped_and_workspace_is_bounded(self):
        session = self.session(method="groups", x="组", y="温度", table="data.csv", toolchain="stage")
        self.assertEqual(session.toolkit.mode, "stage")
        self.assertNotIn("research_write", session.toolkit.allowed("scope"))
        self.assertNotIn("run_python", session.toolkit.allowed("scope"))
        self.assertIn("scholar_search", session.toolkit.allowed("literature"))
        self.assertIn("run_python", session.toolkit.allowed("analysis"))
        self.assertIn("research_write", session.toolkit.allowed("analysis"))
        # A read-only stage cannot write or execute, even if the model asks.
        denied = session.toolkit.invoke("research_write", {"path": "x.md", "content": "x"}, "scope", "GPT · scope")
        self.assertFalse(denied["ok"])
        self.assertIn("未开放", denied["output"])
        denied = session.toolkit.invoke("run_python", {"code": "print(1)"}, "scope", "GPT · scope")
        self.assertFalse(denied["ok"])
        # Path traversal and non-text writes are rejected.
        escaped = session.toolkit.invoke("research_write", {"path": "../escape.md", "content": "x"}, "analysis", "DS · analysis")
        self.assertFalse(escaped["ok"])
        self.assertFalse((session.folder / "escape.md").exists())
        self.assertFalse((session.folder / "work" / "escape.md").exists())
        # The data profile reads the work copy and reports real missingness.
        profile = session.toolkit.invoke("data_profile", {}, "analysis", "DS · analysis")
        self.assertTrue(profile["ok"], profile)
        self.assertIn("温度 | 数值 | 4 | 1", profile["output"])
        self.assertIn("mean=3.75", profile["output"])
        # Writes and code are real, with work/ as cwd and the original still byte-identical.
        written = session.toolkit.invoke("research_write", {"path": "notes/check.md", "content": "真实执行\n"}, "analysis", "DS · analysis")
        self.assertTrue(written["ok"], written)
        self.assertEqual((session.folder / "work" / "notes" / "check.md").read_text(encoding="utf-8"), "真实执行\n")
        code = ("import os, pathlib\n"
                "print('cwd=' + pathlib.Path.cwd().name)\n"
                "print('table=' + pathlib.Path(os.environ['RESEARCH_MAIN_TABLE']).name)\n"
                "pathlib.Path('computed.txt').write_text('tool-computed', encoding='utf-8')\n")
        ran = session.toolkit.invoke("run_python", {"code": code}, "analysis", "DS · analysis")
        self.assertTrue(ran["ok"], ran)
        self.assertIn("cwd=work", ran["output"])
        self.assertIn("table=data.csv", ran["output"])
        self.assertEqual((session.folder / "work" / "computed.txt").read_text(encoding="utf-8"), "tool-computed")
        self.assertEqual((self.root / "data.csv").read_bytes(), self.raw)
        if shutil.which("powershell.exe") or shutil.which("pwsh"):
            shell = session.toolkit.invoke("run_powershell", {"command": "Write-Output 'ps-ok'"}, "analysis", "DS · analysis")
            self.assertTrue(shell["ok"], shell)
            self.assertIn("ps-ok", shell["output"])
        # A populated toolchain.json is written after each call; the Markdown audit
        # is produced when the run is archived.
        data = json.loads((session.folder / "toolchain.json").read_text(encoding="utf-8"))
        self.assertEqual(data["mode"], "stage")
        self.assertEqual(len(data["calls"]), len(session.toolkit.calls))
        self.assertTrue(any(not c["ok"] for c in data["calls"]))
        session.toolkit.write_trace("测试")
        trace = (session.folder / "toolchain.md").read_text(encoding="utf-8")
        self.assertIn("data_profile", trace)
        self.assertIn("run_python", trace)
        self.assertNotIn("\n+", trace)

    def test_scholar_search_registers_real_records_and_partial_failure(self):
        session = self.session(toolchain="stage")
        calls = []
        def source(name, query):
            calls.append((name, query))
            if name == "arXiv":
                raise TimeoutError("offline")
            return [dict(source=name, title="Coating wear study", authors="A and B", year="2026", journal="J Test",
                         doi="10.1000/example", level="摘要节选", excerpt="abstract evidence")]
        # Denied in analysis, allowed in literature.
        denied = session.toolkit.invoke("scholar_search", {"query": "coating wear"}, "analysis", "DS · analysis")
        self.assertFalse(denied["ok"])
        with patch.object(library, "lookup", side_effect=source):
            result = session.toolkit.invoke("scholar_search", {"query": "coating wear", "limit_per_source": 2}, "literature", "DS · literature")
        self.assertTrue(result["ok"], result)
        self.assertIn("[R1] Coating wear study", result["output"])
        self.assertEqual(len(session.papers), 1)  # Crossref and Europe PMC deduplicated.
        self.assertEqual(session.state["refs"], 1)
        self.assertIn("arXiv 检索未完成", result["output"])
        self.assertEqual([c[0] for c in calls], ["Crossref", "arXiv", "Europe PMC"])
        self.assertNotIn("本轮未发起联网检索。", session.state["notes"])
        self.assertTrue(any("工具检索 Crossref 返回 1 条" in x for x in session.state["notes"]))
        self.assertTrue(any("arXiv 检索未完成" in x for x in session.state["notes"]))
        # The new record is available for validation and all on-disk bibliography views update.
        self.assertIn("@misc{R1,", (session.folder / "references.bib").read_text(encoding="utf-8"))
        self.assertIn("[R1]", (session.folder / "work" / "references" / "evidence.md").read_text(encoding="utf-8"))
        session.stages["paper"] = "# 分组比较\n结果 [R1]。"
        self.assertEqual(session.validate_paper(), [])
        # An unregistered identifier still fails.
        session.stages["paper"] = "# 分组比较\n结果 [R9]。"
        self.assertTrue(any("引用编号不在" in x for x in session.validate_paper()))

    def test_public_search_uses_field_boolean_queries_and_topic_ranking(self):
        # A bare arxiv "all:<sentence>" query binds loosely and previously returned unrelated papers.
        q = library._arxiv_query('machine learning coating wear prediction lightweight model')
        self.assertIn('all:"machine learning"', q)
        self.assertIn("all:coating", q)
        self.assertIn(" AND ", q)
        self.assertNotIn("all:prediction", q)
        # Existing field syntax is passed through for advanced callers.
        self.assertEqual(library._arxiv_query('ti:"coatings" AND abs:"wear"'), 'ti:"coatings" AND abs:"wear"')
        # Crossref's OR-like hits are reranked using topic-word evidence from the real records only.
        rows = [
            dict(title="Software defect prediction with ensemble learning", excerpt="a generic software dataset", journal="Software"),
            dict(title="Data-driven prediction of coating wear using machine learning", excerpt="Coating wear experiments", journal="Coatings"),
            dict(title="Tool wear prediction in milling", excerpt="Metal cutting experiments", journal="Manufacturing"),
        ]
        ranked = library._rank_public_rows(rows, "machine learning coating wear prediction lightweight model")
        self.assertIn("coating wear", ranked[0]["title"].lower())
        self.assertEqual({r["title"] for r in ranked}, {r["title"] for r in rows})
        self.assertIn('all:"machine learning"', library._arxiv_query("machine learning corrosion prediction"))
        self.assertIn("all:corrosion", library._arxiv_query("machine learning corrosion prediction"))

    def test_scholar_search_normalizes_sources_and_ignores_unknown_ones(self):
        all_three = ["Crossref", "arXiv", "Europe PMC"]
        # Exact real-world failure: splitting on whitespace broke "Europe PMC" into two invalid tokens.
        for value in ("Crossref,arXiv,Europe PMC", "Crossref, arXiv, Europe PMC", ["Crossref", "arXiv", "Europe PMC"],
                      "crossref; arxiv; europe pmc", "Crossref、arXiv、Europe PMC",
                      "Crossref arXiv EuropePMC", "全部来源", "all", None, "", []):
            self.assertEqual(toolkit._scholar_source_arg(value), (all_three, []), value)
        self.assertEqual(set(toolkit._scholar_source_arg('["arXiv","Crossref","Europe PMC"]')[0]), set(all_three))
        self.assertEqual(toolkit._scholar_source_arg(["arXiv", "ARXIV", "europe_pmc"]), (["arXiv", "Europe PMC"], []))
        found, skipped = toolkit._scholar_source_arg("Crossref and Google Scholar, PubMed, Scopus")
        self.assertEqual(found, ["Crossref", "Europe PMC"])
        self.assertEqual(len(skipped), 2)
        self.assertIn("google scholar", skipped)
        session = self.session(toolchain="stage")
        used = []
        def lookup(source, query):
            used.append(source)
            return [dict(source=source, title="Coating wear machine learning", authors="A and B", year="2026",
                         journal="J Test", doi="10.1000/example", level="摘要节选", excerpt="public abstract evidence")]
        with patch.object(library, "lookup", side_effect=lookup):
            result = session.toolkit.invoke("scholar_search", {
                "query": "coating wear machine learning", "sources": "Crossref,arXiv,Europe PMC, Google Scholar", "limit_per_source": 1
            }, "literature", "A1")
        self.assertTrue(result["ok"], result)
        self.assertEqual(used, all_three)
        self.assertIn("已忽略不支持的来源", result["output"])
        self.assertIn("google scholar", result["output"].lower())
        self.assertTrue(any("已忽略不支持的来源" in n for n in session.state["notes"]))
        rejected = session.toolkit.invoke("scholar_search", {"query": "coating", "sources": "Google Scholar, Scopus"}, "literature", "A1")
        self.assertFalse(rejected["ok"])
        self.assertIn("没有可用的文献来源", rejected["output"])
        self.assertIn("google scholar", rejected["output"].lower())

    def test_readonly_full_and_off_modes(self):
        with self.assertRaises(ValueError):
            lab.configure(dict(toolchain="unbounded-shell"), "x", self.root)
        ro = self.session(method="groups", x="组", y="温度", table="data.csv", toolchain="readonly")
        self.assertIn("data_profile", ro.toolkit.allowed("analysis"))
        self.assertNotIn("run_python", ro.toolkit.allowed("analysis"))
        self.assertFalse(ro.toolkit.invoke("research_write", {"path": "x.md", "content": "x"}, "analysis")["ok"])
        self.assertTrue(ro.toolkit.invoke("data_profile", {}, "analysis")["ok"])
        full = self.session(toolchain="full")
        self.assertIn("run_python", full.toolkit.allowed("scope"))
        self.assertIn("research_write", full.toolkit.allowed("paper"))
        off = self.session(toolchain="off")
        self.assertEqual(off.toolkit.allowed("analysis"), [])
        self.assertFalse(off.toolkit.enabled)
        self.assertFalse(off.toolkit.invoke("research_inventory", {}, "scope")["ok"])
        self.assertIn("已关闭", off.toolkit.prompt("scope"))

    def test_twelve_curated_skills_are_registered_and_routed(self):
        R.scan()
        rows = packs.catalog({})
        ours = [row for row in rows if row["repo"] == "Seow · 内置科研工具链"]
        self.assertEqual(len(ours), 12)
        self.assertEqual({stage: sum(r["stage"] == stage for r in ours) for stage in toolkit.STAGES},
                         {"scope": 2, "literature": 2, "design": 2, "analysis": 3, "paper": 1, "review": 2})
        for row in ours:
            text = R.content(row["id"])
            self.assertGreater(len(text), 1200, row["name"])  # detailed, not a one-line card only
            meta = re.search(r"(?m)^tools:\s*\[([^\]]+)\]", text)
            self.assertIsNotNone(meta, row["name"])
            declared = {x.strip() for x in meta.group(1).split(",")}
            self.assertLessEqual(declared, set(toolkit.STAGE_TOOLS[row["stage"]]), row["name"])
            self.assertEqual(sorted(declared), sorted(toolkit.STAGE_TOOLS[row["stage"]]), row["name"])
            self.assertIn("质量闸门", text, row["name"])
        R.scan()
        picked = workflow.match({}, dict(topic="比较两组温度", preferred=[]))
        for stage in toolkit.STAGES:
            names = [R.skills[sid]["name"] for sid in picked[stage]]
            self.assertTrue(any(name.startswith("seow-") for name in names), (stage, names))

    def test_skill_load_accepts_display_name_and_blank_numeric_arguments(self):
        R.scan()
        session = self.session(toolchain="stage")
        tk = session.toolkit
        tk.current = "design"
        prompt = tk.prompt("design")
        self.assertIn("seow-experiment-design", prompt)
        self.assertIn("name 或 id 均可", prompt)
        # The exact call shape from the real failed mobile-triggered run:
        # the model passed the skill name in id and null/zero numeric args.
        failed_shape = tk.invoke("skill_load", {"id": "seow-experiment-design", "offset": None, "limit": 8000}, "design", "GPT · design")
        self.assertTrue(failed_shape["ok"], failed_shape)
        self.assertIn("# 可复现实验设计", failed_shape["output"])
        self.assertIn("质量闸门", failed_shape["output"])
        # Name/alias args, blank numeric strings and a copied SKILL.md path all resolve.
        for args in (
            {"name": "seow-experiment-design", "offset": "", "limit": ""},
            {"skill": "/seow-experiment-design/SKILL.md"},
            {"slug": "SEOW-EXPERIMENT-DESIGN", "offset": 0, "limit": 900},
        ):
            result = tk.invoke("skill_load", args, "design", "DS · design")
            self.assertTrue(result["ok"], (args, result))
            self.assertIn("可复现实验设计", result["output"])
        # Internal ids still work.
        row = next(x for x in packs.catalog(session.t) if x["name"] == "seow-experiment-design")
        by_id = tk.invoke("skill_load", {"id": row["id"]}, "design", "DS · design")
        self.assertTrue(by_id["ok"], by_id)
        # Empty numeric strings in research_read also use documented defaults.
        read = tk.invoke("research_read", {"path": "evidence.md", "offset": "", "limit": None}, "scope", "GPT · scope")
        self.assertTrue(read["ok"], read)
        self.assertIn("# 文献证据", read["output"])
        # Unknown names get a useful message instead of a misleading permission error.
        missing = tk.invoke("skill_load", {"id": "not-a-real-skill"}, "design", "DS · design")
        self.assertFalse(missing["ok"])
        self.assertIn("没有开放这个科研技能", missing["output"])
        self.assertIn("seow-experiment-design", missing["output"])
        # A group with all skill sharing disabled cannot bypass authorization by name.
        session.t["allSkills"] = False
        denied = tk.invoke("skill_load", {"id": "seow-experiment-design"}, "design", "DS · design")
        self.assertFalse(denied["ok"])
        self.assertIn("没有开放这个科研技能", denied["output"])

    def test_toolkit_stage_context_is_thread_local_and_environment_is_scrubbed(self):
        session = self.session(toolchain="stage")
        tk = session.toolkit
        tk.current = "scope"
        result = {}
        def worker():
            result["inventory"] = tk.invoke("research_inventory", {}, "literature", "A1")
        thread = threading.Thread(target=worker)
        thread.start()
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertTrue(result["inventory"]["ok"], result)
        self.assertIn("当前工具阶段：literature", result["inventory"]["output"])
        self.assertIn("scholar_search", result["inventory"]["output"].splitlines()[3])
        self.assertEqual(tk.current, "scope")
        self.assertEqual(tk.calls[-1]["stage"], "literature")
        with patch.dict(os.environ, {"SEOW_TEST_API_KEY": "should-not-reach-child", "TEMP": os.environ.get("TEMP", "")}):
            env = tk._env()
        self.assertNotIn("SEOW_TEST_API_KEY", env)
        self.assertNotIn("should-not-reach-child", env.values())
        self.assertEqual(env["RESEARCH_WORK_DIR"], str(tk.work))
        self.assertIn("PATH", env)

    def test_public_scholar_query_rejects_sensitive_content_before_network(self):
        session = self.session(toolchain="stage")
        with patch.object(library, "lookup", side_effect=AssertionError("must not contact network")):
            result = session.toolkit.invoke("scholar_search", {"query": "coating password: example123"}, "literature", "A1")
        self.assertFalse(result["ok"])
        self.assertIn("敏感", result["output"])
        self.assertEqual(session.toolkit.calls[-1]["tool"], "scholar_search")
        self.assertFalse(session.toolkit.calls[-1]["ok"])

    def test_cross_stage_workflow_calls_real_tools_then_delivers(self):
        self.prepare(method="groups", x="组", y="温度", table="data.csv", toolchain="stage")
        seen, calls = [], []

        def model(prompt, stream, cancel, *args, **kwargs):
            m = re.search(r"当前阶段：([a-z]+)；模式", prompt)
            self.assertIsNotNone(m, prompt[:500])
            stage = m.group(1)
            has_tool_result = "--- 工具结果 ---" in prompt
            seen.append((stage, has_tool_result))
            index = sum(1 for s, got in seen if s == stage and got)

            def reply(value):
                if isinstance(value, str):
                    stream(value)
                    return value, dict(model="mock", totalTokens=2)
                return '<<TOOL_CALL>>' + json.dumps(value, ensure_ascii=False) + '<<END>>', dict(model="mock", totalTokens=1)

            if stage == "scope":
                if not has_tool_result:
                    return reply({"name": "research_inventory", "arguments": {}})
                calls.append((stage, "research_inventory"))
                self.assertIn("主数据表工作副本：work/inputs/data.csv", prompt)
                return reply("研究方案：比较两组温度，主指标为组均值差，n 与缺失按数据审计。\n"
                             "文献阶段核验证据；设计阶段核对缺失机制；分析阶段复算；论文阶段引用真实编号并复核。")
            if stage == "literature":
                if not has_tool_result:
                    return reply({"name": "scholar_search", "arguments": {"query": "coating temperature"}})
                self.assertIn("[R1] Coating wear study", prompt)
                if index == 1:
                    calls.append((stage, "scholar_search"))
                    return reply({"name": "research_write", "arguments": {"path": "evidence_note.md", "content": "筛选记录：R1 摘要相关。"}})
                calls.append((stage, "research_write"))
                return reply("文献：登记 [R1] 为摘要级线索，尚不能当作全文效应证据；已写 work/evidence_note.md。")
            if stage == "design":
                if not has_tool_result:
                    return reply({"name": "data_profile", "arguments": {}})
                calls.append((stage, "data_profile"))
                self.assertIn("mean=3.75", prompt)
                return reply("设计：两组独立样本，报告均值差、离散度与敏感性；缺失处理需在分析前确认。")
            if stage == "analysis":
                if not has_tool_result:
                    return reply({"name": "run_python", "arguments": {"code":
                        "import os, pathlib, pandas as pd\n"
                        "df=pd.read_csv(os.environ['RESEARCH_MAIN_TABLE'])\n"
                        "print('rows', len(df), 'numeric mean', df['温度'].dropna().mean())\n"
                        "pathlib.Path('computed.txt').write_text('computed by real python', encoding='utf-8')\n"}})
                calls.append((stage, "run_python"))
                self.assertIn("rows 5 numeric mean 3.75", prompt)
                return reply("分析：工具复算 5 行，4 个有效温度，均值 3.75；内置结果与复算口径一致，见 work/computed.txt。")
            if stage == "paper":
                if not has_tool_result:
                    return reply({"name": "research_read", "arguments": {"path": "work/computed.txt"}})
                calls.append((stage, "research_read"))
                self.assertIn("computed by real python", prompt)
                return reply("# 两组温度比较的模拟分析\n\n## 摘要\n仅分析给定数据的 4 个有效温度，不推断因果。\n"
                             "## 方法\n按组描述，不把独立样本误作重复测量。\n## 结果\n两组均值分别为 4 和 3.5；工具复算均值 3.75。\n"
                             "## 讨论\n样本小，关联不能外推为普遍结论；[R1] 仅为摘要级线索。\n## 局限\n存在缺失与未验证混杂。")
            if stage == "review":
                if not has_tool_result:
                    return reply({"name": "research_read", "arguments": {"path": "results.json"}})
                calls.append((stage, "research_read"))
                self.assertIn('"groups"', prompt)
                return reply("已核对文稿、内置结果和工具输出：引用 [R1] 已登记，未发现 Major 问题。\n[PASS]")
            raise AssertionError("unexpected stage " + stage)

        def source(name, query):
            return [dict(source=name, title="Coating wear study", authors="A and B", year="2026", journal="J Test",
                         doi="10.1000/example", level="摘要节选", excerpt="abstract evidence")]

        with patch.object(J.E, "gpt", model), patch.object(J.E, "ds", model), patch.object(library, "lookup", side_effect=source):
            self.assertEqual(J.execute(self.t, "workflow", False, self.ev), "已完成")
        self.assertEqual(calls, [("scope", "research_inventory"), ("literature", "scholar_search"),
                                 ("literature", "research_write"), ("design", "data_profile"),
                                 ("analysis", "run_python"), ("paper", "research_read"),
                                 ("review", "research_read")])
        folder = self.latest()
        state = self.t["researchRuns"][-1]
        self.assertEqual(state["status"], "已复核初稿")
        self.assertEqual(state["toolCalls"], len(calls))
        self.assertEqual(state["toolFailed"], 0)
        self.assertEqual((folder / "work" / "computed.txt").read_text(encoding="utf-8"), "computed by real python")
        self.assertEqual((self.root / "data.csv").read_bytes(), self.raw)
        self.assertTrue((folder / "toolchain.md").is_file())
        self.assertIn("run_python", lab.view(self.t, folder.name, "toolchain.md"))
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["toolchain"]["mode"], "stage")
        self.assertEqual([x["tool"] for x in manifest["toolchain"]["calls"]], [x[1] for x in calls])
        self.assertIn("work/computed.txt", manifest["sha256"])
        self.assertIn("toolchain.md", state["files"])
        self.assertIn("work/computed.txt", state["files"])
        self.assertTrue(any(e.get("tool", "").startswith("research:") for e in self.t["events"]))
        self.assertIn("[R1]", (folder / "paper.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
