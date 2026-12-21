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
