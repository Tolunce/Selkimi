"""Turn-local dispatch, project mediation and attention for workflow nodes."""
import json, re, threading, fnmatch, queue
import chat_cards, engines as E, workflows as W, interjection as I, longterm as L
import group_context as C, group_tools as G, toolbox, providers

def check(ev):
    if ev.is_set():raise E.Stopped()

def validate(spec,check=True):
    wf=W.normalize(spec)
    roles=set()
    seen=set()
    todo=[wf['start']]
    if W.node_by_id(wf,wf['start'])['type']!='agent':
        raise ValueError('起点需要一名接单成员。')
    while todo:
        k=todo.pop()
        if k in seen:continue
        seen.add(k)
        n=W.node_by_id(wf,k)
        if not n:raise ValueError('工作流缺少目标节点。')
        if n['type']=='end':continue
        if n['type']=='agent':
            roles.add(n['role'])
            if check and n['role'] not in W.ROLES:providers._entry(n['role'])
        if n['type']=='parallel':
            todo.extend(n.get('branches',[]))
            if n.get('join'):todo.append(n['join'])
        edges=W.outgoing(wf,k)
        if n['type']=='agent' and (len(edges)>1 or any(e['when']!='always' for e in edges)):
            raise ValueError('成员只能连接一个后续步骤，条件分支请使用复核判断。')
        if n['type']=='gate' and sorted(e['when'] for e in edges)!=['fail','pass']:
            raise ValueError('复核判断需要通过与需修改两条连线。')
        todo.extend(e['to'] for e in edges)
    if len(seen)!=len(wf['nodes']):raise ValueError('部分节点没有接入流程，请补齐连线。')
    if len(roles)<2:raise ValueError('群协作需要至少两个不同的模型。')
    return wf

def clipped(text,size):
    if size<=0:return ''
    if size<80:return text[:size]
    return C.clip(text,size)[:size]

def pack(parts,limit):
    """High priority first, with independent per-source caps. No growing tool transcript."""
    out=[]
    for text,cap in parts:
        if text and limit>2:
            part=clipped(text,min(cap,limit-2))
            out.append(part)
            limit-=len(part)+2
    return '\n\n'.join(out)

MARKER=re.compile(r'<<\s*TOOL_CALL|<tool_call>|[|｜]DSML',re.I)
def review_node(n,wf):
    if n.get('teamRole') in ('reviewer','debugger','team-lead'):return True
    dest=W.node_by_id(wf,W.choose_next(wf,n['id']) or '') or {}
    return dest.get('type') in ('end','gate') or n['id'] in ('audit','review','wrap','final')

class StepCancel:
    """Cancel only the in-flight request if a newer instruction supersedes it."""
    def __init__(self,task,stop,revision):
        self.task,self.stop,self.revision=task,stop,revision

    def is_set(self):
        with I.LOCK:
            return self.stop.is_set() or bool(self.task.get("steerQueue")) or len(self.task.get("steerDeliveredItems") or [])!=self.revision

    def wait(self,timeout):
        import time
        deadline=time.monotonic()+timeout
        while not self.is_set():
            left=deadline-time.monotonic()
            if left<=0:return False
            self.stop.wait(min(.08,left))
        return True

class Team:
    def __init__(self,t,wf,user,cancel,skills):
        self.t=t
        self.cancel=cancel
        self.ws=G.Workspace(t,cancel)
        self.wf=wf
        self.user=user
        self.skills=skills
        self.history=C.history(t,user)
        self.lock=threading.RLock()
        self.long=wf.get('longHorizon')
        self.budget=22000 if self.long else 128000
        self.plan=''
        self.revision=0
        self.last_edit_revision=-1
        self.approval=-1
        self.reviewed=set()
        # Set by research.Run.attach for a research-workstation turn.  The lab
        # owns the stage-scoped tool registry, run workspace and audit trail.
        self.lab=None
        self.peers=[n for n in wf['nodes'] if n['type']=='agent' and n['id']!=wf['start'] and not review_node(n,wf)]
        if not self.peers:self.peers=[n for n in wf['nodes'] if n['type']=='agent' and n['id']!=wf['start']]
        self.roster=wf['start']+' · '+W.node_by_id(wf,wf['start'])['role']+' · 本轮负责分析，不做文件修改\n'+'\n'.join(n['id']+' · '+n['role']+' · '+n['title']+' · '+str(n.get('prompt',''))[:130] for n in self.peers)
        self.t['assignments']=[]
        self.lh=None
        self.receipt_ok=True

    def accept(self,n,text):
        if self.long and n['id']=='work':
            receipt=L.parse_receipt(text)
            self.receipt_ok=L.complete_receipt(receipt) and receipt.get('status') in ('完成','已完成','completed','done')
        if n['id']==self.wf['start']:
            self.plan=text
            agents={x['id']:x for x in self.peers+[n]}
            rows=[]
            for line in text.splitlines():
                m=re.match(r'^\s*(?:[-*]|\d+[.、])?\s*\[([\w-]+)\]\s*(.+?)\s*[|｜]\s*(.+)',line)
                if m and m[1] in agents:
                    rows.append(dict(owner=m[1],member=agents[m[1]]['role'],task=m[2][:500],accept=m[3][:360],status='待处理'))
            if not any(r['owner']!=n['id'] for r in rows):
                rows=[dict(owner=x['id'],member=x['role'],task=x['title'],accept='对照原始要求和接单计划核验',status='待处理') for x in self.peers]
            self.t['assignments']=rows[:32]
        for r in self.t['assignments']:
            if r['owner']==n['id']:r['status']='已提交' if not self.ws.blocked else '部分受阻'

    def steering(self):
        with I.LOCK:
            I.claim(self.t)
            return len(I.delivered(self.t)),I.delivered_block(self.t,tail=256)

    def tool(self,n,name,args,actor,read_only):
        if getattr(self,"lab",None) is not None:
            return self.lab.invoke_tool(name,args,n,actor,read_only)
        if name in ('fs_edit','fs_create'):
            if read_only:return dict(ok=False,output='规划与复核步骤只读。')
            owns=n.get('owns') or []
            if n.get('teamRole')=='implementer' and (not owns or not any(fnmatch.fnmatchcase(str(args.get('path','')).replace('\\','/'),pat) for pat in owns)):
                return dict(ok=False,output='文件不在此成员的可写范围。请在工作流里明确指定文件。')
            self.reviewed.clear()
            if self.ws.version and self.revision!=self.last_edit_revision:
                return dict(ok=False,output='插话后旧修改已失效，请在下一轮重新提交。')
            self.last_edit_revision=self.revision
        if name in ('lh_memory_search','lh_context','lh_memory_write') and self.lh:
            if name=='lh_memory_write' and read_only:return dict(ok=False,output='复核时不写入记忆')
            return toolbox.execute(name,args,self.t,actor=actor)
        if name=='lh_read' and self.lh:
            path=str(args.get('file',''))
            if path not in {row['file'] for row in self.lh.timeline()}:
                return dict(ok=False,output='仅允许本轮已归档的文件。')
            p=self.lh.dir/path
            if not p.resolve().is_relative_to(self.lh.dir.resolve()) or p.stat().st_nlink!=1:
                return dict(ok=False,output='无效的档案路径。')
            i=max(0,int(args.get('offset',0)))
            body=p.read_text(encoding='utf-8')[i:i+6000]
            if E.flash.SENSITIVE.search(body):return dict(ok=False,output='档案包含敏感信息。')
            return dict(ok=True,output=body)
        if name=='skill_load':
            if not self.t.get('allSkills',True) and args.get('id') not in self.t.get('skills',[]):
                return dict(ok=False,output='请使用已选的群技能 ID')
            sid=toolbox._resolve_skill_id(args)
            args={**args,'limit':min(3500 if self.long else 10000,int(args.get('limit') or 16000))}
            if self.t.get('allSkills',True) or sid in self.t.get('skills',[]):
                return toolbox.execute(name,args,self.t,actor=actor)
            return dict(ok=False,output='该技能不在本群。')
        return self.ws.invoke(name,args,actor)

    def run(self,n,base,invoke,stream,reset,parallel=False,interruptible=False):
        lead=n['id']==self.wf['start']
        readonly=parallel or lead or review_node(n,self.wf)
        lab=getattr(self,"lab",None)
        lab_tools=bool(lab and lab.supports_tools(n))
        actor=n['role']+' · '+n['id']
        assigned=[r for r in self.t['assignments'] if r['owner']==n['id']]
        for r in assigned:r['status']='处理中'
        if lead:
            duty=(lab.lead_duty(self.roster) if lab is not None else
                  '先完整读取任务。此时不使用工具、不讨论调用方法。按语义目标拆分，保留否定要求、依赖和验收条件，'
                  '复杂问题先区分事实、假设、根因和证据缺口。你在此步直接完成分析，把具体交付分给其余成员。简单请求只分一项。保留本步骤要求的契约。逐行写 [节点id] 具体交付 | 验收条件 。'
                  '只从下列执行成员中分配，复核由流程另行安排。相互独立的工作分开，注明先后依赖。\n'+self.roster)
        else:
            duty=('优先处理最新插话和未解决的阻断项。只推进自己负责的工作，复用已验证成果。给下一位说明完成项、证据、未决项和下一步。'
                  '首句概括实际结果。工具受阻时交代影响，继续其余任务，禁止讨论调用语法或虚构执行。')
            if assigned:duty+='\n本步分工\n'+'\n'.join(x['task']+' | '+x['accept'] for x in assigned)
            if readonly:duty+='\n此步只读。逐项检查用户原始目标、限制、交付证据及最新补充。'
        if self.long and not lead:duty+='\n可用 lh_context、lh_memory_search、lh_read(file,offset) 读取本轮档案。记忆仅供参考。'
        seen=set()
        blocks=[]
        usage={}
        failures=0
        count=0
        cap=24 if self.long else (lab.toolkit.cap if lab_tools else 8)
        while True:
            check(self.cancel)
            revision,steer=self.steering()
            if revision!=self.revision:
                seen.clear()
                failures=0
                blocks=[x for x in blocks if '工具结果' in x][-1:]
            self.revision=revision
            stopped=self.ws.blocked or count>=cap
            if stopped:
                rules='工具已暂停。根据已有证据完成其余任务，不再调用工具。'
            elif lead:
                rules=lab.tool_prompt(n) if lab_tools else ''
            else:
                rules=lab.tool_prompt(n) if lab is not None else self.ws.describe()
            if self.long and not lead and not readonly:rules+='\n可用 lh_memory_write(text,kind,key) 记录已核验决定。'
            # The lead reads the unabridged intake. Workers prioritise new instructions
            # and the most recent evidence; optional skills/history fill spare space.
            if lead:
                parts=[(steer,24000),(duty,2400),('完整原始要求\n'+self.user,len(self.user)+20),
                       (n['prompt'],4500),('同群前情\n'+self.history if self.history else '',7000),
                       (self.skills,4000),(rules,7500),('\n'.join(blocks[-2:]),1000)]
            elif not self.long:
                parts=[(steer,24000),(duty,2400),(base,54000),(rules,19000),
                       ('\n'.join(blocks[-3:])[-12000:],12000),('接单计划\n'+self.plan,4200),
                       (self.history,14000),(self.skills,8000)]
            else:
                priority=base.split('### 4. ',1)[-1].split('### 6. ',1)[0].split('### 7. ',1)[0]
                parts=[(steer,4500),(duty,1500),(n['prompt'],1500),(self.plan,2100),
                       (priority,3200),(rules,2900),('\n'.join(blocks[-3:])[-4000:],4000),
                       (base,5200),(self.skills,1600),(self.history,1500)]
            if readonly and not lead and self.ws.changes:
                diffs='\n'.join(c['diff'] for c in self.ws.cards.values())
                if diffs in pack(parts,self.budget):self.reviewed.add(n['role'])
            prompt=pack(parts,max(self.budget,len(self.user)+42000) if lead else self.budget)
            if E.flash.SENSITIVE.search(prompt):raise ValueError('共享上下文含疑似敏感信息，请先脱敏。')
            reset()
            gate=toolbox._StreamGate(stream,reset)
            token=StepCancel(self.t,self.cancel,revision)
            try:
                result=invoke(prompt,gate.push,token) if interruptible else invoke(prompt,gate.push)
            except E.Stopped:
                check(self.cancel)
                if token.is_set():
                    gate.finish(True)
                    continue
                raise
            check(self.cancel)
            text=result[0]
            if self.lh:
                self.lh.meta['lastRequestChars']=len(prompt)
            if not str(text or '').strip():raise ValueError('成员未返回可核验的内容。')
            usage=toolbox._merge_usage(usage,result[1])
            if I.has_pending(self.t) or revision!=len(I.delivered(self.t)):
                gate.finish(True)
                if not MARKER.search(text):blocks.append('插话前的草稿，仅保留与新要求一致的成果：\n'+clipped(text,3000))
                continue
            calls=toolbox.parse_tool_calls(text) if MARKER.search(text) else []
            if calls and not toolbox.is_tool_wire_output(text):calls=[]
            if not calls and not MARKER.search(text):
                gate.finish(False)
                self.accept(n,text)
                return text,usage,*result[2:]
            gate.finish(True)
            if (lead and not lab_tools) or stopped or not calls:
                chat_cards.add_log(self.t,n['title']+' · 工具请求',[],raw=text,status='warn',summary='没有执行。已回到当前分工。')
                failures+=1
                if lead and failures>1:
                    summary='已按原始要求分工。\n'+'\n'.join('['+a['id']+'] '+a['title']+' | 逐条对照用户要求' for a in self.peers)
                    self.accept(n,summary)
                    return (summary,usage,*result[2:])
                if stopped:
                    self.ws.blocked='工具请求未能完成'
                    return ('此项受阻，未执行该请求。',usage,*result[2:])
                blocks.append('工具请求无效。回到用户目标，直接输出本步交付。')
            for name,args in calls[:cap-count]:
                check(self.cancel)
                if I.has_pending(self.t) or revision!=len(I.delivered(self.t)):break
                key=(name,json.dumps(args,sort_keys=True),self.ws.version)
                if key in seen and not (lab and name in ('TaskList','TaskOutput','TaskGet','ListAgents','CronList','SendMessage','EnterPlanMode','ExitPlanMode','EnterWorktree','ExitWorktree')):
                    failures=2
                    break
                seen.add(key)
                count+=1
                with self.lock:
                    try:r=self.tool(n,name,args,actor,readonly)
                    except Exception as exc:r=dict(ok=False,output=str(exc)[:180])
                failures=0 if r.get('ok') else failures+1
                blocks.append('--- 工具结果 ---\n'+name+' '+json.dumps(args,ensure_ascii=False)[:240]+'\n'+toolbox._format_result_for_model(r))
                if failures>=2:break
            if failures>=2:
                self.ws.blocked='检测到重复请求、连续失败或已达到调用上限'
                chat_cards.add_log(self.t,n['title']+' · 暂停工具',[],raw=text,status='warn',summary=self.ws.blocked+'，继续其余工作。')
            elif count>=cap:
                if lab is not None:
                    chat_cards.add_log(self.t,n['title']+' · 工具调用达到上限',[],raw=text,status='warn',
                                       summary='本轮工具调用达到 '+str(cap)+' 次，请根据已有结果交付。')
                else:
                    self.ws.blocked='检测到重复请求、连续失败或已达到调用上限'
                    chat_cards.add_log(self.t,n['title']+' · 暂停工具',[],raw=text,status='warn',summary=self.ws.blocked+'，继续其余工作。')


    def approve(self,roles):
        if not self.ws.changes:return
        if self.last_edit_revision!=len(I.delivered(self.t)):return
        if sum(len(c['diff']) for c in self.ws.cards.values())>16000:return
        if all(any(r in self.reviewed and r!=a.split(' · ')[0] for r in roles) for a in self.ws.authors.values()):
            self.ws.approved=self.ws.version
            self.approval=self.last_edit_revision

def external(role,prompt,sink,ev):
    result=queue.Queue()
    def call():
        try:result.put(providers.chat(role,prompt,lambda x:None if ev.is_set() else sink(x),ev))
        except Exception as exc:result.put(exc)
    threading.Thread(target=call,daemon=True).start()
    while True:
        check(ev)
        try:out=result.get(timeout=.15)
        except queue.Empty:continue
        if isinstance(out,Exception):raise out
        return out
