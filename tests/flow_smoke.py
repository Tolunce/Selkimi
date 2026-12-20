import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import os,tempfile,threading,json
from pathlib import Path
from unittest.mock import patch
tmp=tempfile.TemporaryDirectory()
os.environ['LOCALAPPDATA']=tmp.name
import jobs as j
r=Path(tmp.name)/'test'; r.mkdir()
(r/'calc.py').write_text("x=1\n")
def job(write=True):
 t=j.create()
 t.update(project=str(r),route="handoff",mode="team",steps=[j.step("定位")],messages=[dict(who="我",text="检查计算结果",write=write)])
 return t
calls=[]
def ds(prompt,*a,**k):
 calls.append('ds')
 if '定位相关文件' in prompt or '现场判断工作量' in prompt:return json.dumps(dict(files=['calc.py'],terms=['x'])),{}
 if 'edits":[' in prompt:return json.dumps(dict(summary='ok',edits=[dict(path='F1',old='x=1',new='x=2')])),{}
 return json.dumps(dict(summary='done',refs=[dict(path='F1',start=1,end=1)])),{}
def lead(t,p,cancel,**kw):
 if kw.get('planning'):
  calls.append('plan')
  return json.dumps(dict(goal='work',actions=[dict(file='calc.py',title='calc',check='x')])),{},'GPT'
 calls.append('review')
 return json.dumps({'pass':True,'comment':'ok'}),{},'GPT'
def run(t,route,write):
 return j.run_handoff(t,route,write,threading.Event(),"")
with patch.object(j.E,'ds',ds),patch.object(j,'lead_call',lead):
 t=job()
 assert run(t,'preview',True)=='方案就绪'
 assert calls==['ds','plan']
 t['steps']=[j.step("恢复")]
 assert run(t,'handoff',True)=='已完成'
 assert calls==['ds','plan','ds','review'] and (r/'calc.py').read_text().strip()=='x=2'
 t=job(False)
 assert run(t,'handoff',False)=='已完成'
 assert t['flow']['phase']=='已完成'
 t['steps']=[j.step("审查")]
 calls.clear()
 assert run(t,'resume',False)=='已完成' and calls==['review']
 t=job(False)
 def fail(p,*a,**k):
  if '定位相关文件' in p:return ds(p)
  raise j.E.flash.InterruptedResponse("test")
 with patch.object(j.E,'ds',fail):
  assert run(t,'handoff',False)=='已完成' and t['packages'][-1]['evidenceOnly']
 t=job(False)
 def reject(t,p,cancel,**kw):
  if kw.get("review"):return json.dumps({"pass":False,"comment":"test rejection"}),{},"GPT"
  return lead(t,p,cancel,**kw)
 with patch.object(j,'lead_call',reject):
  assert run(t,'handoff',False)=='需修改'
 calls.clear()
 t=job(False)
 with patch.object(j.dispatch,'decide',lambda *a,**kw:dict(outcome='ds',complexity='simple')):
  assert run(t,'handoff',False)=='已完成'
  assert calls==['ds','ds'],calls
 print("graph integration ok")


