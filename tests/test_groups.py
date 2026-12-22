import json,os,sys,tempfile,threading,unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sandbox=tempfile.TemporaryDirectory()
os.environ["LOCALAPPDATA"]=sandbox.name
import coordination as D,interjection as I
from concurrent.futures import ThreadPoolExecutor
import jobs as J,group_context as C,group_tools as G,workflows as W,toolbox,resources as R

def call(name,**kw):
    return '<<TOOL_CALL>>'+json.dumps(dict(name=name,arguments=kw))+'<<END>>'

class GroupTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)/'涂料项目'
        root.mkdir()
        (root/'demo.py').write_text('x=1\n')
        (root.parent/'sibling.py').write_text('outside')
        self.root=root
        self.ev=threading.Event()
        self.t=J.create()
        self.t.update(project=str(root),rootIdentity=G.identity(root),allowEdits=True,allSkills=False)
        self.ws=G.Workspace(self.t,self.ev)
        def direct(item):
            task,route,write,cancel=item
            try:task['status']=J.run_workflow(task,cancel)
            finally:J.active.pop(task['id'],None)
        immediate=patch.object(J.q,'put',direct)
        immediate.start()
        self.addCleanup(immediate.stop)

    def test_file_scope(self):
        (self.root/'nested/.git').mkdir(parents=True)
        (self.root/'nested/x.py').write_text("x=0")
        (self.root/'link.py').hardlink_to(self.root.parent/'sibling.py')
        for p in ['../sibling.py','nested/x.py','link.py','..\\sibling.py',str(self.root.parent/'sibling.py'),'demo.py:stream','.env']:
            with self.assertRaises(ValueError):self.ws.read(p)
        self.assertEqual(self.ws.run('fs_list',{},'a'),'demo.py')
        for n in ['shell','pwsh','execute']:
            with self.assertRaises(ValueError):self.ws.run(n,{},'a')
        self.assertEqual(self.ws.read('demo.py'),'x=1\n')
        self.t['rootIdentity']=[1,0]
        with self.assertRaises(ValueError):self.ws.read('demo.py')

    def test_name_and_path(self):
        G.guard_request(self.t,'请帮我改涂料项目')
        for text in ['请帮我改海豹项目','先做分析\n然后修改海豹项目','改 '+str(self.root.parent/'sibling.py')]:
            with self.assertRaises(ValueError):G.guard_request(self.t,text)
        with self.assertRaises(ValueError):G.guard_request({},'帮我改涂料项目')

    def test_shared_history(self):
        self.t.update(messages=[dict(who='我',text='旧项目'),dict(who='我',text='仅私用',private=True),
             dict(who='GPT',text='个人回复'),dict(who='我',text='此前的目标'),dict(who='GPT',text='甲回答'),
             dict(who='DS',text='乙回答'),dict(who='DS',text='过期结果',superseded=True)],contextStart=1)
        got=C.history(self.t,'接着做')
        for x in ['甲回答','乙回答','此前的目标']:self.assertIn(x,got)
        for x in ['旧项目','个人回复','仅私用','过期结果']:self.assertNotIn(x,got)

    def test_skill_limit(self):
        with patch.dict(R.skills,{'k':dict(id='k',text='have',name='k')},clear=True):
            with self.assertRaises(ValueError):self.ws.run('skill_load',dict(id='k'),'GPT')
            self.t['skills']=['k']
            for actor in ['GPT','DS','openai:x']:
                self.assertEqual(self.ws.run('skill_load',dict(id='k'),actor),'have')


    def test_gate_requires_final_standalone_verdict(self):
        for answer in ('曾经写了 [PASS]，还有缺项','[PASS]\n未通过','请写 [PASS]','{"pass":true}'):
            self.assertIsNot(W.workflow_passed(answer),True)
        self.assertTrue(W.workflow_passed('证据充分\n[PASS]'))

    def test_whole_intake_and_assignment_for_external(self):
        wf=W.builtin_review_loop()
        wf['nodes'][1]['role']='openai:CaseSensitive'
        t=self.t
        t['groupFlow']=wf
        t['messages']=[dict(who='GPT',text='前文甲'),dict(who='DS',text='前文乙')]
        user='开始。'+'分组内容'*2500+'中间不能丢。'+'更多内容'*2500+'最后做表。'
        seen=[]
        def engine(p,stream,ev,*a,**kw):
            seen.append(p)
            if kw.get('review'):return '已复核\n[PASS]',{}
            return '先分析再整理\n[plan] 分析 | 标出异常\n[deliver] 表格 | 核对原文',{}
        def ext(role,p,sink,ev):
            seen.append(p)
            self.assertEqual(role,'openai:CaseSensitive')
            return '已整理数据',{}
        with patch.object(J.E,'gpt',engine),patch.object(J.providers,'chat',ext),patch.object(J.providers,'_entry',lambda role:None):
            J.group_send(t,dict(text=user))

        self.assertEqual(t['status'],'已完成',t['error'])
        self.assertEqual(len(seen),3)
        self.assertTrue(all(user in prompt and '前文甲' in prompt and '前文乙' in prompt for prompt in seen))
        self.assertIn('已整理数据',seen[-1])
        self.assertIn('本步分工',seen[1])
        self.assertEqual([r['member'] for r in t['assignments']],['GPT','openai:CaseSensitive'])

    def test_parallel_steer_broadcast(self):
        wf=W.builtin_agent_teams()
        team=D.Team(self.t,wf,'原始目标',self.ev,'')
        ready=threading.Barrier(3,action=lambda:I.enqueue(self.t,"最新要求"))
        def review(node):
            def invoke(p,sink):
                if '最新要求' not in p:
                    ready.wait(timeout=3)
                    return '[REVISE]',{}
                return '[PASS]',{}
            return team.run(W.node_by_id(wf,node),'背景',invoke,None,lambda:None,True)[0]
        with ThreadPoolExecutor(max_workers=2) as pool:
            notices=[pool.submit(review,k) for k in ('review_spec','review_quality')]
            ready.wait(timeout=3)
            self.assertEqual([n.result() for n in notices],['[PASS]','[PASS]'])
        self.assertEqual(len(I.delivered(self.t)),1)

    def test_repeated_malformed_call_returns_to_delivery(self):
        for bad in ('<<TOOL_CALL>>{"command":"do not run"}<<END>>',call('fs_list')):
            wf=W.builtin_review_loop()
            team=D.Team(self.t,wf,'目标',self.ev,'')
            seen=[]
            def invoke(p,sink):
                seen.append(p)
                return ('继续整理已知部分' if '工具已暂停' in p else bad),{}
            result=team.run(wf['nodes'][1],'目标',invoke,None,lambda:None)
            self.assertEqual(len(seen),3)
            self.assertTrue(team.ws.blocked)
            self.assertEqual(result[0],'继续整理已知部分')

    def test_hybrid_tool_wire_format_executes_without_false_warning(self):
        wf=W.builtin_review_loop()
        team=D.Team(self.t,wf,'目标',self.ev,'')
        seen=[]
        hybrid=('<<TOOL_CALL>>'+json.dumps({"name":"fs_list","arguments":{}})
                +'</｜｜DSML｜｜ parameter>\n</｜｜DSML｜｜ invoke>\n</｜｜DSML｜｜ calls>')
        def invoke(p,sink):
            seen.append(p)
            if len(seen)==1:return hybrid,{}
            return '已根据真实目录核对。',{}
        result=team.run(wf['nodes'][1],'目标',invoke,None,lambda:None)
        self.assertEqual(result[0],'已根据真实目录核对。')
        self.assertEqual(len(seen),2)
        self.assertIn('--- 工具结果 ---',seen[1])
        self.assertFalse(team.ws.blocked)
        self.assertFalse(any(e.get('status')=='warn' and e.get('title','').endswith('工具请求') for e in self.t.get('events',[])))

    def test_tool_blocked_when_steer_arrives_before_edit(self):
        wf=W.builtin_review_loop()
        team=D.Team(self.t,wf,'目标',self.ev,'')
        def invoke(p,sink):
            if '不改了' in p:return '改为说明',{}
            I.enqueue(self.t,'不改了')
            return call('fs_edit',path='demo.py',old='1',new='2'),{}
        result=team.run(wf['nodes'][1],'修改',invoke,None,lambda:None)
        self.assertEqual(result[0],'改为说明')
        self.assertFalse(team.ws.changes)

    def test_worker_prompt_limit_after_tools(self):
        wf=W.builtin_long_horizon()
        team=D.Team(self.t,wf,'目标',self.ev,'示例'*10000)
        seen=[]
        def invoke(p,sink):
            seen.append(p)
            if len(seen)==1:return call('fs_read',path='demo.py'),{}
            return '完成',{}
        team.run(wf['nodes'][1],'上游材料'*9000,invoke,None,lambda:None)
        self.assertEqual(len(seen),2)
        self.assertTrue(all(len(p)<=22000 for p in seen))
        self.assertIn('x=1',seen[-1])
    def test_review_commit_and_no_self_approval(self):
        for role in ['DS','GPT']:
            t=self.t
            t['groupFlow']['nodes'][2]['role']=role
            counter=[0]
            def engine(p,*a,**kw):
                if '独立复核者' in p:return '已核对\n[PASS]',{}
                if '先完整读取任务' in p:return '检查',{}
                counter[0]+=1
                if counter[0]==1:return call('fs_edit',path='demo.py',old='x=1',new='x=2'),{}
                return '已暂存',{}
            with patch.object(J.E,'gpt',engine),patch.object(J.E,'ds',engine):
                J.group_send(t,dict(text='修改变量'))

            self.assertEqual((self.root/'demo.py').read_text().strip(),'x=2' if role=='GPT' else 'x=1',t['error'])
            self.assertEqual(t['status'],'已完成' if role=='GPT' else '需修改')

    def test_cancel_current_step_without_stopping_team(self):
        wf=W.builtin_review_loop()
        team=D.Team(self.t,wf,'完成表格',self.ev,'')
        calls=[]
        def model(prompt,sink,token):
            calls.append(prompt)
            if len(calls)==1:
                I.enqueue(self.t,'保留小数')
                self.assertTrue(token.is_set())
                raise J.E.Stopped()
            self.assertIn('保留小数',prompt)
            self.assertFalse(token.is_set())
            return '已保留小数',{}
        reply=team.run(wf['nodes'][1],'完成表格',model,None,lambda:None,interruptible=True)
        self.assertEqual(reply[0],'已保留小数')
        self.assertEqual(len(calls),2)
        self.assertFalse(self.ev.is_set())

    def test_late_steer_invalidates_staged_edit(self):
        t=self.t
        def engine(prompt,*args,**kw):
            if '先完整读取任务' in prompt:return '检查',{}
            if '独立复核者' in prompt:
                if '保留原文件' not in prompt:I.enqueue(t,'保留原文件')
                return '已核验\n[PASS]',{}
            if '--- 工具结果 ---' in prompt:return '已提交',{}
            return call('fs_edit',path='demo.py',old='x=1',new='x=2'),{}
        with patch.object(J.E,'gpt',engine),patch.object(J.E,'ds',engine):
            J.group_send(t,dict(text='更新变量'))
        self.assertEqual((self.root/'demo.py').read_text().strip(),'x=1')
        self.assertTrue(any(e.get('status')=='discarded' for e in t['events']))
        self.assertNotEqual(t['status'],'已完成')

    def test_incomplete_receipt_cannot_promote_claims(self):
        import longterm
        t=self.t
        wf=W.builtin_long_horizon()
        wf['max_rounds']=1
        t['groupFlow']=wf
        def engine(prompt,*args,**kw):
            if '先完整读取任务' in prompt:return '交付记录',{}
            if '独立验收审计者' in prompt:return '通过\n[PASS]',{}
            return '【交接回执】\n状态：完成\n已核实：未经核对的声明',{}
        with patch.object(J.E,'gpt',engine),patch.object(J.E,'ds',engine):
            J.group_send(t,dict(text='整理记录'))
        self.assertEqual(t['status'],'需修改')
        self.assertFalse(any(e.get('status')=='verified' for e in longterm.info(t)['ledger']))
