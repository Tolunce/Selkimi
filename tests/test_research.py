"""Isolated workstation tests. No live models, user tasks or outbound requests."""
import io
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import uuid

_SANDBOX = tempfile.TemporaryDirectory()
os.environ["LOCALAPPDATA"] = _SANDBOX.name
BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE))
import group_context
import group_tools as G
import jobs as J
import research as lab
from research import analysis, library
import resources as R
import workflows as W


class ResearchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.root = self.folder/"study"
        self.root.mkdir()
        (self.root/"data.csv").write_bytes("组,温度\n甲,3\n甲,5\n乙,7\n乙,0\n乙,NA\n".encode())
        self.t = dict(id=uuid.uuid4().hex, turn=uuid.uuid4().hex, messages=[], events=[],
                      steps=[], skills=[], allSkills=False, project=str(self.root), allowEdits=True,
                      rootIdentity=G.identity(self.root), groupFlow=W.builtin_research())
        self.ev = threading.Event()
        for m in (patch.object(J,"save"),patch.object(R,"DATA", self.folder/"db"),patch.object(J.takeover,"exhausted",return_value=False)):
            m.start()
            self.addCleanup(m.stop)

    def prepare(self,**options):
        cfg = lab.configure(options, "比较预测结果", self.root)
        wf = self.t["groupFlow"]
        self.t.update(workflowRun=dict(id=wf["id"],name=wf["name"],definition=wf,research=cfg))
        self.t["messages"].append(dict(who="我",text=cfg["topic"],turn=self.t["turn"]))
        return cfg

    def latest(self):
        return lab.directory(self.t, self.t['researchRuns'][-1]['id'])

    def test_integration_review_and_repair(self):
        self.prepare(demo=True)
        seen=[]
        def model(prompt, stream, cancel, *args, **kw):
            self.assertIn("模拟数据",prompt)
            if "直接交付可编辑" in prompt and "先完整读取任务" not in prompt:
                seen.append("paper")
                self.assertIn("0.745223",prompt)
                text = "# 模拟实验\n## 结果\n折外误差下降。"
                if seen.count("paper")==1:
                    text += "见 [R99]。"
                else:
                    self.assertIn("引用编号不在", prompt)
            elif "只读审稿" in prompt:
                seen.append("review")
                text = "已核对\n[PASS]"
            else:
                text = "模拟数据，已检查。"
            stream(text)
            return text, dict(model="mock")
        with patch.object(J.E,"gpt",model), patch.object(J.E,"ds",model):
            self.assertEqual(J.execute(self.t,"workflow",False,self.ev),"已完成")
        self.assertEqual(seen,["paper","review"]*2)
        folder = self.latest()
        self.assertIn("R99",(folder/"paper-1.md").read_text(encoding="utf8"))
        self.assertNotIn("R99",(folder/"paper.md").read_text(encoding="utf8"))
        self.assertEqual(self.t["researchRuns"][-1]["status"],"已复核初稿")
        self.assertTrue((folder/"review.md").is_file())
        self.assertEqual(self.t["workflowRun"]["round"],2)

    def run_goal(self, reviews, same=False):
        self.prepare(toolchain="off")
        drafts=[]
        def model(prompt,stream,cancel,*args,**kwargs):
            text="设计方案"
            if "只读审稿" in prompt:
                text=next(reviews)
            elif "直接交付可编辑" in prompt and "先完整读取任务" not in prompt:
                if drafts:self.assertIn(drafts[-1],prompt)
                text="# 研究计划 "+str(0 if same else len(drafts))
                drafts.append(text)
            stream(text)
            return text,dict(model="mock")
        with patch.object(J.E,"gpt",model), patch.object(J.E,"ds",model):
            return J.execute(self.t,"workflow",False,self.ev)

    def test_goal_continues_past_step_and_round_limits(self):
        self.assertEqual(self.run_goal(iter(["补充设计\n[REVISE]"]*5+["[PASS]"])),"已完成")
        self.assertEqual(self.t["workflowRun"]["round"],6)
        self.assertEqual(self.t["researchRuns"][-1]["status"],"已复核方案")

    def test_goal_pauses_on_missing_data(self):
        self.assertEqual(self.run_goal(iter(["[PAUSE] 缺少原始数据"])),"目标等待")
        self.assertIn("原始数据",self.t["researchRuns"][-1]["pause"])

    def test_goal_pauses_on_identical_draft(self):
        self.assertEqual(self.run_goal(iter(["[REVISE]"]*3),True),"目标等待")
        self.assertIn("同一稿件",self.t["researchRuns"][-1]["pause"])

    def test_goal_retries_unclear_review(self):
        self.assertEqual(self.run_goal(iter(["不确定","[PASS]"])),"已完成")

    def test_local_only_demo_and_replay(self):
        self.prepare(local=True,demo=True)
        with patch.object(J.E,"gpt",side_effect=AssertionError), patch.object(J.E,"ds",side_effect=AssertionError),patch.object(library,"lookup",side_effect=AssertionError):
            self.assertEqual(J.execute(self.t,"workflow",False,self.ev),"已完成")
        folder=self.latest()
        cfg=json.loads((folder/"analysis.json").read_text(encoding="utf8"))
        prev=json.loads((folder/"results.json").read_text(encoding="utf8"))
        self.assertAlmostEqual(prev["linear_mae"],.745223,places=5)
        self.assertEqual(prev["n"],96)
        self.assertEqual(cfg["method"],"benchmark")
        self.assertIn("模拟",(folder/"paper.md").read_text(encoding="utf8"))
        for suffix in ("pdf","svg","png"):
            self.assertTrue((folder/("figure."+suffix)).is_file())
        with patch.object(sys,"argv",["reproduce.py",str(folder/"demo.csv"),"--out",str(folder/"again")]),patch("builtins.print"):
            runpy.run_path(str(folder/"reproduce.py"),run_name="__main__")
        self.assertEqual((folder/"results.json").read_bytes(),(folder/"again"/"results.json").read_bytes())

    def test_xlsx_headers_and_missing(self):
        import openpyxl
        w=openpyxl.Workbook()
        for row in [["id","值"],["a",0],["b",5],["c",None],["d","nan"]]:
            w.active.append(row)
        buf=io.BytesIO()
        w.save(buf)
        data=buf.getvalue()
        self.assertEqual(analysis.headers(data,".xlsx"),["id","值"])
        result=analysis.measure(data,dict(method="describe",table="a.xlsx",x="",y="值"),self.folder)
        self.assertEqual((result["mean"],result["excluded"]),(2.5,2))

    def test_folder_inputs_readonly_and_group_summary(self):
        self.prepare(local=True, method="groups", x="组", y="温度",table="data.csv")
        before=(self.root/"data.csv").read_bytes()
        J.execute(self.t,"workflow",False,self.ev)
        folder=self.latest()
        result=json.loads((folder/"results.json").read_text(encoding="utf8"))
        self.assertEqual(result["excluded"],1)
        self.assertEqual(sorted(x["mean"] for x in result["groups"]),[3.5,4])
        self.assertEqual((self.root/"data.csv").read_bytes(),before)
        self.assertEqual(list(self.root.iterdir()),[self.root/"data.csv"])
        self.assertTrue(lab.view(self.t,folder.name,"figure.png").startswith("data:image/png"))
        with self.assertRaises(ValueError):lab.view(self.t,folder.name,"../data.csv")
        with self.assertRaises(ValueError):lab.view(dict(self.t,researchRuns=[]),folder.name,"paper.md")

    def test_no_data_and_scope(self):
        self.prepare(local=True)
        J.execute(self.t,"workflow",False,self.ev)
        folder=self.latest()
        self.assertFalse((folder/"results.json").exists())
        self.assertFalse((folder/"figure.png").exists())
        self.assertIn("未计算",(folder/"paper.md").read_text(encoding="utf8"))
        nested=self.root/"other"
        (nested/".git").mkdir(parents=True)
        (nested/"a.pdf").write_bytes(b"test")
        (self.root/"copy.csv").hardlink_to(self.root/"data.csv")
        self.assertEqual(library.inventory(self.root)["papers"],[])
        for rel in ("../data.csv","copy.csv","other/a.pdf","C:/another/table.csv","bad.txt:foo.pdf"):
            with self.assertRaises(ValueError):library.permitted(self.root,rel)
        self.t["rootIdentity"]=[0,0]
        with self.assertRaises(ValueError):library.read(self.t,"data.csv")

    def test_search_partial_failure_dedupe(self):
        def source(name,q):
            self.assertEqual(q,"open query")
            if name=="arXiv":raise TimeoutError
            return [dict(doi="10.1000/xyz",title="A",excerpt="abstract",source=name)]
        with patch.object(library,"lookup",source):
            papers,notes=library.collect(self.t,dict(papers=[],query="open query"),lambda:None)
        self.assertEqual([p["id"] for p in papers],["R1"])
        self.assertIn("arXiv 检索未完成"," ".join(notes))
        for query in ("sk-"+"a"*23,"C:/secret-study","https://test.invalid"):
            with self.assertRaises(ValueError):lab.configure(dict(query=query),"test",self.root)

    def test_stopped_and_failed_engine(self):
        self.prepare()
        self.ev.set()
        with self.assertRaises(J.E.Stopped):
            J.execute(self.t,"workflow",False,self.ev)
        self.assertEqual(self.t["researchRuns"][-1]["status"],"已停止")
        self.ev.clear()
        self.prepare(method="describe",table="data.csv",y="温度")
        with patch.object(J.E,"gpt",side_effect=ValueError("stub failure")):
            with self.assertRaisesRegex(ValueError,"stub failure"):
                J.execute(self.t,"workflow",False,self.ev)
        self.assertTrue((self.latest()/"results.csv").is_file())
        self.assertTrue((self.latest()/"paper.docx").is_file())
        self.assertEqual(self.t["researchRuns"][-1]["status"],"异常")

    def test_approval_and_skills(self):
        self.prepare()
        session=lab.Run(self.t,self.ev)
        session.record(dict(id="paper"),"未查证的 DOI 10.1038/unknown","DS",1)
        session.record(dict(id="review"),"[PASS]","DS",1)
        self.assertIsNotNone(W.workflow_pause(session.gate("[PASS]")))
        self.assertIn("未登记","".join(session.issues))
        with patch.dict(R.skills,{"fake":dict(id="fake",name="literature-review",text="review")},clear=True):
            self.assertEqual(lab.workflow.match(self.t)["literature"],[])
            self.t["skills"]=["fake"]
            self.assertEqual(lab.workflow.match(self.t)["literature"],["fake"])
        self.t.update(messages=[dict(who="我",text="local study",localOnly=True)])
        self.assertNotIn("local study",group_context.history(self.t,"study"))

    def test_routing_and_pinned_skills(self):
        R.scan()
        rows=lab.packs.catalog({})
        names=[item["name"] for item in rows]
        self.assertEqual(len(names),len(set(names)))
        self.assertIn("scipilot-figure-skill",names)
        for row in rows:
            self.assertTrue(R.content(row["id"]).strip(),row["name"])
        pinned=next(x["id"] for x in rows if x["name"]=="academic-figure-prompt")
        chosen=lab.workflow.match({},dict(topic="绘图",preferred=[pinned]))
        self.assertEqual(chosen["analysis"][0],pinned)
        self.assertIn("academic-figure-prompt",lab.workflow.skill_text([pinned]))
        with self.assertRaises(ValueError):
            lab.workflow.match(dict(allSkills=False),dict(topic="x",preferred=[pinned]))
        self.assertEqual(lab.packs.catalog(dict(allSkills=False)),[])

    def test_reject_bad_tables(self):
        with self.assertRaises(ValueError):analysis.headers(b"x,x\n2,4",".csv")
        for table in (b"x,y\n1,2\n1,nan", b"x,y\n"+b"1,2\n"*10):
            with self.assertRaises(ValueError):
                analysis.measure(table,dict(table="a.csv",method="benchmark",x="x",y="y"),self.folder)

    def test_long_numeric_doi_kept_in_local_bibliography_only(self):
        self.prepare()
        session=lab.Run(self.t,self.ev)
        session.prepare()
        session.shared=""
        session.papers=[dict(id="R1",source="Crossref",title="Study",year="2026",
                             authors="",doi="10.1234/123456789012345678",level="摘要节选",excerpt="observed")]
        team=type("Team",(),{})()
        ctx=session.context(dict(id="paper"),team)
        self.assertIn("[R1] 摘要节选",ctx)
        self.assertNotIn("123456789012345678",ctx)
        self.assertIn("123456789012345678",library.citation(session.papers[0]))

class AgentControlTests(unittest.TestCase):
    setUp=ResearchTests.setUp
    prepare=ResearchTests.prepare

    def controller(self,**options):
        self.prepare(**options)
        run=lab.Run(self.t,self.ev)
        run.prepare()
        c=lab.control.Console(run)
        self.addCleanup(c.close)
        return c

    def test_quick_does_not_touch_tools_or_inputs(self):
        self.prepare(agentMode="quick",query="public query")
        with patch.object(J.E,"gpt",return_value=("直接答复",{})) as gpt,patch.object(lab.Run,"prepare",side_effect=AssertionError):
            self.assertEqual(J.execute(self.t,"workflow",False,self.ev),"已完成")
        self.assertEqual(gpt.call_count,1)
        self.assertFalse(gpt.call_args.kwargs["tools_enabled"])
        self.assertEqual(self.t["messages"][-1]["text"],"直接答复")

    def test_solo_no_delegation_and_real_tool(self):
        self.prepare(agentMode="solo")
        replies=[('<<TOOL_CALL>>{"name":"research_inventory","arguments":{}}<<END>>',{}),("独立研究方案",{})]
        with patch.object(J.E,"gpt",side_effect=replies) as gpt,patch.object(J.E,"ds",side_effect=AssertionError):
            self.assertEqual(J.execute(self.t,"workflow",False,self.ev),"已完成")
        self.assertEqual(gpt.call_count,2)
        self.assertIn("研究问题",gpt.call_args.args[0])
        self.assertEqual(self.t["researchRuns"][-1]["toolCalls"],1)
        self.assertIn("未独立复核",self.t["researchRuns"][-1]["status"])

    def test_cluster_parallel_synthesis(self):
        self.prepare(agentMode="cluster")
        both=threading.Barrier(2,timeout=5)
        seen=[]
        def model(prompt,stream,stop,*args,**kwargs):
            if prompt.startswith("你是独立研究成员"):
                both.wait()
                return "并发证据到达",{}
            if "先完整读取任务" in prompt:return "[literature] 研究甲 | 检查\n[design] 研究乙 | 交付",{}
            seen.append(prompt)
            return ("[PASS]" if "只读审稿" in prompt else "方案"),{}
        with patch.object(J.E,"gpt",model),patch.object(J.E,"ds",model):
            self.assertEqual(J.execute(self.t,"workflow",False,self.ev),"已完成")
        self.assertIn("并发证据到达",seen[0])
        self.assertEqual([x["status"] for x in self.t["researchConsole"]["tasks"]],["completed"]*2)

    def test_cluster_ds_literature_worker_resolves_effort_and_calls_online_search(self):
        # Regression for desktop cluster runs: A1/A2 are DS workers. The node
        # policy "auto" must be resolved before calling the strict DS engine,
        # and a literature worker must be allowed to invoke scholar_search.
        c=self.controller(agentMode="cluster")
        looked=[]
        def lookup(source,query):
            looked.append((source,query))
            return [dict(source=source,title="Coating wear machine learning",authors="A and B",year="2026",journal="J Test",
                         doi="10.1000/example",level="摘要节选",excerpt="public abstract evidence")]
        def ds(prompt,sink,stop,effort="low",selected="deepseek-flash"):
            self.assertIn(effort,lab.control.reasoning.DS_EFFORTS)
            if prompt.startswith("你是独立研究成员"):
                if "工具结果 scholar_search" not in prompt:
                    call={"name":"scholar_search","arguments":{"query":"coating wear machine learning","limit_per_source":1}}
                    return "<<TOOL_CALL>>"+json.dumps(call)+"<<END>>",{}
                self.assertIn("[R1] Coating wear machine learning",prompt)
                return "已完成公开文献检索并核对摘要 [R1]",{}
            return "主流程的 DS 结果",{}
        with patch.object(library,"lookup",side_effect=lookup),patch.object(J.E,"ds",side_effect=ds):
            key=c.launch({"prompt":"检索涂料机器学习文献并核对摘要","stage":"literature"})
            c.join()
            self.assertEqual(c.jobs[key]["status"],"completed",c.jobs[key]["output"])
            self.assertIn("[R1]",c.jobs[key]["output"])
            self.assertEqual([x[0] for x in looked],["Crossref","arXiv","Europe PMC"])
            self.assertTrue(all(x[1]=="coating wear machine learning" for x in looked))
            self.assertTrue(any(x["tool"]=="scholar_search" and x["ok"] and x["actor"]==key for x in c.run.toolkit.calls))
            self.assertEqual(len(c.run.papers),1)
            self.assertIn("R1",c.run.papers[0]["id"])
            self.assertIn("R1",(c.run.folder/"references.bib").read_text(encoding="utf8"))

    def test_task_resume_todo_and_mail(self):
        c=self.controller()
        with patch.object(J.E,"ds",return_value=("调查依据",{})) as model:
            key=c.launch({"prompt":"复核数据"})
            c.join()
            self.assertIn("调查依据",c.call("TaskGet",{"id":key},"scope")["output"])
            c.call("SendMessage",{"to":key,"message":"补充定义"},"scope")
            c.join()
            self.assertIn("补充定义",model.call_args.args[0])
            self.assertIn("调查依据",model.call_args.args[0])
            self.assertTrue(c.call("TodoWrite",{"todos":[dict(content="完成验收")]},"scope")["ok"])
            self.assertEqual(self.t["researchConsole"]["todos"][0]["status"],"pending")

    def test_individual_task_stop(self):
        c=self.controller()
        def delayed(prompt,sink,ev,*a,**kw):
            ev.wait(3)
            raise J.E.Stopped()
        with patch.object(J.E,"ds",delayed):
            key=c.launch({"prompt":"等待取消"})
            self.assertTrue(c.call("TaskStop",{"id":key},"scope")["ok"])
            c.join()
            self.assertEqual(c.jobs[key]["status"],"stopped")
            self.assertFalse(self.ev.is_set())

    def test_child_hybrid_tool_wire_executes_once(self):
        c=self.controller(agentMode="delegate")
        calls=[]
        def ds(prompt,sink,stop,effort="low",selected="deepseek-flash"):
            self.assertIn(effort,lab.control.reasoning.DS_EFFORTS)
            calls.append(prompt)
            if len(calls)==1:
                return ('<<TOOL_CALL>>'+json.dumps({"name":"research_inventory","arguments":{}})
                        +'</｜｜DSML｜｜ parameter></｜｜DSML｜｜ invoke></｜｜DSML｜｜ calls>'),{}
            self.assertIn("工具结果 research_inventory",prompt)
            return "已核对研究材料并交付。",{}
        with patch.object(J.E,"ds",side_effect=ds):
            key=c.launch({"stage":"literature","prompt":"核对本轮研究材料"})
            c.join()
            self.assertEqual(c.jobs[key]["status"],"completed",c.jobs[key]["output"])
            self.assertEqual(len(calls),2)
            self.assertTrue(any(x["tool"]=="research_inventory" and x["ok"] and x["actor"]==key for x in c.run.toolkit.calls))
            self.assertFalse(any(not x["ok"] for x in c.run.toolkit.calls))

    def test_worker_budget_gets_final_turn_and_keeps_evidence(self):
        tool_call='<<TOOL_CALL>>'+json.dumps({"name":"research_inventory","arguments":{}})+'<<END>>'
        c=self.controller(agentMode="delegate")
        c.run.toolkit.mode="readonly"
        prompts=[]
        def final_model(prompt,sink,stop,effort="low",selected="deepseek-flash"):
            prompts.append(prompt)
            if "工具调用额度已用尽" not in prompt:return tool_call,{}
            return "已完成文献检索，交付三条已核实证据与缺口说明。",{}
        with patch.object(J.E,"ds",side_effect=final_model):
            key=c.launch({"stage":"literature","prompt":"检索并汇总文献"})
            c.join()
        self.assertEqual(c.jobs[key]["status"],"completed",c.jobs[key]["output"])
        self.assertIn("已完成文献检索",c.jobs[key]["output"])
        self.assertEqual(len(c.run.toolkit.calls),c.run.toolkit.cap)
        self.assertTrue(all(x["ok"] for x in c.run.toolkit.calls))
        self.assertIn("工具调用额度已用尽",prompts[-1])
        self.assertTrue(all("不要再调用工具" in p or "工具调用额度已用尽" in p for p in prompts[c.run.toolkit.cap:]))

    def test_worker_budget_fallback_preserves_real_tool_outputs(self):
        tool_call='<<TOOL_CALL>>'+json.dumps({"name":"research_inventory","arguments":{}})+'<<END>>'
        c=self.controller(agentMode="delegate")
        c.run.toolkit.mode="readonly"
        def stubborn(prompt,sink,stop,effort="low",selected="deepseek-flash"):
            return tool_call,{}
        with patch.object(J.E,"ds",side_effect=stubborn):
            key=c.launch({"stage":"literature","prompt":"检索并汇总文献"})
            c.join()
        self.assertEqual(c.jobs[key]["status"],"completed",c.jobs[key]["output"])
        self.assertEqual(len(c.run.toolkit.calls),c.run.toolkit.cap)
        self.assertIn("未能取得模型的最终综述",c.jobs[key]["output"])
        self.assertIn("工具结果 research_inventory",c.jobs[key]["output"])
        self.assertNotIn("<<TOOL_CALL>>",c.jobs[key]["output"])

    def test_plan_and_worktree(self):
        c=self.controller()
        args=dict(path="note.md",content="isolated")
        self.assertTrue(c.call("EnterPlanMode",{},"analysis")["ok"])
        self.assertFalse(c.call("research_write",args,"analysis")["ok"])
        self.assertFalse(c.call("TaskCreate",dict(prompt="不能启动"),"analysis")["ok"])
        c.call("ExitPlanMode",{},"analysis")
        self.assertTrue(c.call("EnterWorktree",{},"analysis")["ok"])
        self.assertTrue(c.call("research_write",args,"analysis")["ok"])
        self.assertIn("isolated",c.call("research_read",dict(path="work/note.md"),"analysis")["output"])
        self.assertTrue(c.call("ExitWorktree",{},"analysis")["ok"])
        self.assertFalse((c.run.toolkit.work/"note.md").exists())

    def test_ask_and_skip(self):
        import time
        c=self.controller()
        for skip in (True,False):
            c.question=None
            th=threading.Thread(target=c.ask,args=({"questions":["输入范围","对照组"],"timeout":3},))
            th.start()
            for _ in range(100):
                if c.question:break
                time.sleep(.01)
            c.respond(dict(id=c.question["id"],skip=skip,answers=["全体","甲组"]))
            th.join(2)
            self.assertEqual(c.question["status"],"skipped" if skip else "answered")
        self.assertEqual(c.ask(dict(questions=["超时"],timeout=1))["status"],"timeout")
        self.ev.set()
        self.assertEqual(c.ask(dict(questions=["取消"],timeout=1))["status"],"interrupted")

    def test_schedule_requires_activation_and_runs_once(self):
        from types import SimpleNamespace
        import time
        sched=lab.schedule
        calls=[]
        fake=SimpleNamespace(tasks={"t":self.t},active={},lock=threading.RLock(),save=lambda t:None,
                             group_send=lambda t,d:calls.append(d["text"]))
        row=sched.edit(self.t,"CronCreate",dict(cron="* * * * *",prompt="周期任务"))
        at=time.time()+65
        sched.tick(fake,at)
        self.assertFalse(calls)
        sched.edit(self.t,"CronToggle",row,user=True)
        sched.tick(fake,at)
        sched.tick(fake,at)
        self.assertEqual(calls,["周期任务"])
        sched.edit(self.t,"CronDelete",row)
        self.assertFalse(self.t["researchCrons"])

    def test_delegate_calls_task_tools_and_feeds_paper(self):
        self.prepare(agentMode="delegate")
        called=[]
        def model(prompt,stream,stop,*args,**kwargs):
            if prompt.startswith("你是独立研究成员"):
                called.append("child")
                return "子任务独立交付",{}
            if "先完整读取任务" in prompt:
                if "--- 工具结果 ---" in prompt:return "分工完成",{}
                called.append("lead")
                return '<<TOOL_CALL>>{"name":"Agent","arguments":{"prompt":"提取证据","stage":"literature"}}<<END>>',{}
            if "只读审稿" in prompt:return "[PASS]",{}
            if "直接交付可编辑" in prompt:
                self.assertIn("子任务独立交付",prompt)
                called.append("paper")
            return "项目计划",{}
        with patch.object(J.E,"gpt",model),patch.object(J.E,"ds",model):
            self.assertEqual(J.execute(self.t,"workflow",False,self.ev),"已完成")
        self.assertEqual(called,["lead","child","paper"])

    def test_pending_task_and_update(self):
        c=self.controller()
        key=c.launch(dict(prompt="初始说明",status="pending"))
        self.assertEqual(c.jobs[key]["status"],"pending")
        with patch.object(J.E,"ds",return_value=("核验完成",{})) as ds:
            self.assertTrue(c.call("TaskUpdate",dict(id=key,prompt="新增核验",status="in_progress"),"scope")["ok"])
            self.assertIn("核验完成",c.call("TaskOutput",dict(id=key),"scope")["output"])
            self.assertIn("新增核验",ds.call_args.args[0])

    def test_research_members_are_project_specific(self):
        wf=self.t["groupFlow"]
        members={n["id"]:dict(n) for n in wf["nodes"] if n["type"]=="agent"}
        members["analysis"]["role"]="GPT"
        changed=lab.project_team(wf,members)
        self.assertEqual(W.node_by_id(changed,"analysis")["role"],"GPT")
        self.assertEqual(W.node_by_id(wf,"analysis")["role"],"DS")
        leaky={k:dict(v) for k,v in members.items()}
        leaky["scope"]["prompt"]="password: should-not-be-saved"
        with self.assertRaises(ValueError):
            lab.project_team(wf,leaky)
        members["review"]["role"]=members["paper"]["role"]
        with self.assertRaises(ValueError):lab.project_team(wf,members)
