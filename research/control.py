"""Per-run agent control plane. No process objects or locks in the saved group."""
from concurrent.futures import ThreadPoolExecutor
import copy
import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid

import coordination
import engines as E
import group_context as C
import interjection as I
import reasoning
import toolbox
from flash import SENSITIVE
from . import schedule, toolkit

LIVE={}
MODES=("quick","solo","delegate","cluster")
TOOLS=set("""Agent Task Workflow SendMessage ListAgents TaskCreate TaskUpdate TaskList TaskGet TaskOutput TaskStop
TodoWrite EnterPlanMode ExitPlanMode EnterWorktree ExitWorktree AskUserQuestion CronCreate CronList CronDelete""".split())
GUIDE="""协作控制工具与科研工具使用同一 <<TOOL_CALL>>{"name":"工具名","arguments":{}}<<END>> 格式。
TodoWrite(todos:[{content,status}])，状态 pending/in_progress/completed。EnterPlanMode() 只读，ExitPlanMode() 恢复原权限。
EnterWorktree() 创建独立工作副本，ExitWorktree() 返回，保留副本不合并。
AskUserQuestion(questions:[{question,options:[字符串]}],timeout:300) 仅在必要时等待用户。CronCreate(cron:五段本地时间,prompt) 需用户启用，CronDelete(id)，CronList()。
TaskList()，TaskGet(id)，TaskOutput(id,wait:true)，TaskStop(id)，ListAgents()，SendMessage(to,message) 用任务编号或 main。"""
DELEGATE="""Agent 或 Task 或 TaskCreate(prompt,stage) 动态启动后台成员，stage 选 literature/design/analysis/paper。
Workflow(tasks:[{prompt,stage}]) 批量派发。TaskCreate 可选 status=pending 只建任务，TaskUpdate(id,status=in_progress,prompt) 启动或更新任务，Agent(resume:id,prompt) 续聊。通过 TaskOutput 获取结果。"""


class Stop:
    def __init__(self,parent):
        self.parent=parent
        self.event=threading.Event()

    def is_set(self):
        return self.event.is_set() or self.parent.is_set()

    def wait(self,timeout):
        deadline=time.monotonic()+timeout
        while not self.is_set() and time.monotonic()<deadline:
            self.event.wait(min(.1,max(0,deadline-time.monotonic())))
        return self.is_set()


def text(value,limit=5000):
    if not isinstance(value,str) or not value.strip() or len(value)>limit or SENSITIVE.search(value):
        raise ValueError("请提供有效且已脱敏的内容。")
    return value.strip()


def _auto_role(node,role):
    """Use the same auto effort buckets as the main workflow nodes."""
    blurb=str(node.get("title",""))+" "+str(node.get("id",""))
    if re.search(r"复核|审查|验收|审阅|评审|核对|review",blurb,re.I):
        return "review"
    if re.search(r"规划|计划|拆解|立项|契约|planning|brief",blurb,re.I):
        return "planning"
    return "team" if role=="DS" else "execute"


def ask_model(run,node,prompt,stop,enabled):
    coordination.check(stop)
    if SENSITIVE.search(prompt):raise ValueError("材料含疑似敏感信息。")
    role=node["role"]
    requested=str(node.get("effort") or "auto")
    sink=lambda _:None
    if role=="GPT":
        effort=requested if requested in reasoning.GPT_EFFORTS else reasoning.resolve(run.t,"GPT",_auto_role(node,role))
        return E.gpt(prompt,sink,stop,run.t.get("gptModel",""),effort=effort,tools_enabled=enabled)
    if role=="DS":
        # DeepSeek's transport accepts only off/low/high/max. Workflow agent
        # records carry the policy value "auto"; resolve it exactly like the
        # main workflow does before handing it to the strict DS engine.
        effort=requested if requested in reasoning.DS_EFFORTS else reasoning.resolve(run.t,"DS",_auto_role(node,role))
        return E.ds(prompt,sink,stop,effort,run.t.get("dsModel","deepseek-flash"))
    return coordination.external(role,prompt,sink,stop)


class Console:
    def __init__(self,run):
        self.run=run
        self.t=run.t
        self.mode=run.cfg.get("agentMode","delegate")
        self.nodes={n["id"]:n for n in self.t["workflowRun"]["definition"]["nodes"] if n["type"]=="agent"}
        self.lock=threading.RLock()
        self.search_lock=threading.Lock()
        self.launch_count=0
        self.pool=ThreadPoolExecutor(max_workers=4,thread_name_prefix="research")
        self.jobs={}
        self.tokens={}
        self.box={"main":[]}
        self.futures={}
        self.trees={}
        self.plan=False
        self.todos=[]
        self.question=None
        self.history=[]
        self.closed=False
        self.audit=[]
        self.publish()
        LIVE[self.t["id"]]=self

    def publish(self):
        self.t["researchConsole"]=dict(run=self.run.key,mode=self.mode,plan=self.plan,
            tree=self.trees.get("main",("",""))[0],tasks=copy.deepcopy(list(self.jobs.values())),
            todos=copy.deepcopy(self.todos),question=copy.deepcopy(self.question),closed=self.closed,
            messages=copy.deepcopy(self.history[-24:]),events=list(self.audit[-20:]))

    def close(self):
        if self.closed:return
        with self.lock:
            self.closed=True
            for row in self.jobs.values():
                if row["status"]=="pending":row["status"]="stopped"
        for token in self.tokens.values():token.event.set()
        self.pool.shutdown(wait=True)
        if self.question and self.question["status"]=="waiting":self.question["status"]="interrupted"
        self.publish()
        LIVE.pop(self.t["id"],None)
        (self.run.folder/"agents.json").write_text(json.dumps(self.t["researchConsole"],ensure_ascii=False,indent=2),encoding="utf8")

    def guide(self,child=False):
        if not self.run.toolkit.enabled:return ""
        info=GUIDE
        if not child and self.mode in ("delegate","cluster"):info+="\n"+DELEGATE
        if child:info="你可用 SendMessage(to,message) 向其他任务编号或 main 发消息，ListAgents() 查看成员。"
        if self.plan:info+="\n当前为只读规划模式。"
        if not child and self.todos:info+="\n当前待办："+str(self.todos)[:800]
        if not child and self.box["main"]:info+="\n成员消息："+str(self.box["main"][-4:])[:1200]
        return info

    def summary(self):
        with self.lock:
            return "\n".join([f"{x['id']} {x['stage']} {x['status']} {x.get('output','')[:1800]}" for x in self.jobs.values()]
                             +self.box["main"][-8:])[-14000:]

    def launch(self,args):
        if self.mode not in ("delegate","cluster") or self.plan or self.closed:
            raise ValueError("当前模式不能派发成员。")
        prompt=text(args.get("prompt") or args.get("description") or args.get("subject"))
        with self.lock:
            if self.closed:raise ValueError("本轮已结束。")
            if self.launch_count>=32:raise ValueError("本轮派发次数已达上限。")
            key=args.get("resume")
            if key:
                row=self.jobs[key]
                if row["status"] in ("running","queued","stopping"):raise ValueError("任务仍在执行，请用 SendMessage。")
                self.box[key].append("继续要求："+prompt)
            else:
                if len(self.jobs)>=16:raise ValueError("本轮最多 16 个独立任务。")
                stage=args.get("stage","literature")
                if stage not in ("literature","design","analysis","paper") or stage not in self.nodes:
                    raise ValueError("请指定已有的执行阶段。")
                key="A"+str(len(self.jobs)+1)
                row=dict(id=key,stage=stage,role=self.nodes[stage]["role"],prompt=prompt,output="",status="queued")
                self.jobs[key]=row
                self.box[key]=[]
            if args.get("status")=="pending" and not args.get("resume"):
                row["status"]="pending"
                self.publish()
                return key
            self.launch_count+=1
            row["status"]="queued"
            token=self.tokens[key]=Stop(self.run.cancel)
            self.futures[key]=self.pool.submit(self.worker,key,token)
            self.publish()
            return key

    def worker(self,key,stop):
        with self.lock:
            row=self.jobs[key]
            row["status"]="running"
            self.publish()
        try:
            node=self.nodes[row["stage"]]
            base=("你是独立研究成员 "+key+"，仅完成分配项。实际结果必须有证据，无法完成请说明。原始问题\n"+
                  self.run.cfg["topic"]+"\n阶段职责\n"+node["prompt"]+"\n分工\n"+row["prompt"]+"\n上次答复\n"+row["output"][-6000:]+
                  "\n材料摘要\n"+self.run.state.get("summary","")+self.run.brief[:3000]+
                  "\n"+str(self.run.papers)[:8000])
            answer,usage=self.loop(key,node,base,stop)
            coordination.check(stop)
            with self.lock:
                row.update(output=answer[:24000],status="completed")
        except Exception as exc:
            with self.lock:
                row.update(status="stopped" if stop.is_set() else "failed",output=str(exc)[:500])
        finally:
            with self.lock:self.publish()

    def loop(self,key,node,base,stop):
        main=key=="main"
        stage=node["id"]
        enabled=self.run.toolkit.enabled and self.mode!="quick"
        blocks=[]
        usage={}
        cap=self.run.toolkit.cap if enabled else 0
        used=0
        finalizing=False
        final_tries=0
        while True:
            coordination.check(stop)
            if main:
                I.claim(self.t)
                steer=I.delivered_block(self.t,tail=256)
            else:steer=""
            with self.lock:
                messages="\n".join(self.box[key][-12:])
                count=len(self.box[key])
            if finalizing:
                rules=("工具调用额度已用尽（本成员已执行 "+str(used)+" 次），不得再调用任何工具，"
                       "不要输出 <<TOOL_CALL>>、DSML 或任何调用标记。仅依据下面已返回的真实工具结果和材料，"
                       "直接交付分工成果；明确哪些已完成、还有哪些证据缺口。")
            elif enabled:
                rules=self.guide(not main)+"\n"+self.run.toolkit.prompt(stage)
            else:
                rules="只输出答案，不调用任何工具。"
            prompt=base+"\n"+rules+"\n"+"\n".join(blocks)[-18000:]+"\n收到的消息\n"+messages+"\n"+steer
            result=ask_model(self.run,node,prompt,stop,enabled and not finalizing)
            coordination.check(stop)
            usage=toolbox._merge_usage(usage,result[1])
            out=result[0].strip()
            if not out:raise ValueError("智能体未给出结果。")
            if (count!=len(self.box[key]) or (main and I.has_pending(self.t))):
                blocks.append("前次草稿："+out[:4000])
                continue
            if finalizing:
                if not coordination.MARKER.search(out):return out,usage
                final_tries+=1
                if final_tries<=2:
                    blocks.append("上一条仍含工具调用语法，但工具额度已经用尽，未执行。请直接输出最终交付，不再附带任何调用标记。")
                    continue
                # Never turn all the successful evidence gathered before the
                # budget ran out into a bare failure message. Keep a
                # deterministic excerpt labelled as unfinished synthesis.
                actual="\n\n".join(x for x in blocks if x.startswith("工具结果 "))[-9000:]
                fallback=("工具调用额度已用尽，未能取得模型的最终综述。以下为已完成工具调用的真实结果摘录，"
                          "可用于后续核对，不应视为已完成本分工的综合。")
                if actual:fallback+="\n"+actual
                return fallback[:12000],usage
            if not coordination.MARKER.search(out):return out,usage
            if not enabled:raise ValueError("当前模式禁止工具调用。")
            calls=toolbox.parse_tool_calls(out)
            if not calls or not toolbox.is_tool_wire_output(out):raise ValueError("无效工具请求。")
            remaining=max(0,cap-used)
            if not remaining:
                finalizing=True
                continue
            batch=calls[:min(4,remaining)]
            for name,args in batch:
                r=self.call(name,args,stage,key)
                blocks.append("工具结果 "+name+" "+str(r["output"])[:7000])
            used+=len(batch)
            if len(calls)>len(batch):
                blocks.append("本次回复还有 "+str(len(calls)-len(batch))+" 个工具请求因额度不足未执行。")
            if used>=cap:
                finalizing=True
                blocks.append("工具调用额度已用尽（"+str(used)+" 次）。停止调用工具，请立即基于以上真实结果直接交付本分工成果。")

    def single(self):
        node=self.nodes[self.t["groupFlow"]["start"]]
        base=self.run.cfg["topic"]+"\n同群前情\n"+C.history(self.t,self.run.cfg["topic"])[:9000]
        if self.mode=="solo":
            if any(m.get("imageCount") and m.get("turn")==self.t.get("turn") for m in self.t["messages"]):
                import image_intake
                base=image_intake.shared(self.t,base,self.run.cancel)
            node=dict(node,id="solo")
            base+=("\n你独立完成研究、分析、自查和最终交付，不派发其他模型。只报告有证据的事实。"
                   +self.run.brief[:6000]+self.run.state["summary"]+str(self.run.papers)[:10000])
        answer,usage=self.loop("main",node,base,self.run.cancel)
        self.t["messages"].append(dict(who=node["role"],text=answer,at=time.time(),turn=self.t.get("turn"),
            node=self.mode,usage=usage,partial=False,groupProject=self.t.get("project","")))
        self.run.stages["paper"]=answer
        self.run.actors["paper"]=node["role"]
        self.t["settling"]=True
        return "已完成"

    def fanout(self):
        if self.mode=="cluster" and len(self.futures)<2 and not self.plan:
            rows=[x for x in self.t.get("assignments",[]) if x["owner"] in ("literature","analysis","design")]
            if len(rows)<2:rows=[dict(owner=k,task=self.nodes[k]["title"]) for k in ("literature","design","analysis") if k in self.nodes]
            for x in rows[:4]:
                self.launch(dict(stage=x["owner"],prompt=x["task"]+"。验收："+x.get("accept","")))
        self.join()

    def join(self):
        while True:
            with self.lock:
                f=next((x for x in self.futures.values() if not x.done()),None)
            if f is None:return
            while not f.done():
                coordination.check(self.run.cancel)
                time.sleep(.05)
            f.result()

    def branch(self,key):
        if key in self.trees:raise ValueError("已在独立工作区。")
        src=self.run.toolkit
        branch=copy.copy(src)
        label=key+"-"+uuid.uuid4().hex[:8]
        folder=self.run.folder/"worktrees"/label
        if folder.resolve()!=folder:raise ValueError("无效工作目录。")
        folder.parent.mkdir(parents=True,exist_ok=True)
        git=shutil.which("git")
        if git:
            # A fresh private repository has no remote or access to the source project's history.
            env={k:v for k,v in os.environ.items() if not k.upper().startswith("GIT_")}
            env.update(GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull)
            def git_call(*args):
                subprocess.run([git,"-c","core.hooksPath="+os.devnull,*args],cwd=folder.parent,
                    env=env,check=True,capture_output=True,timeout=15,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            repo=label+".git"
            git_call("init","--bare","--template=",repo)
            git_call("--git-dir="+repo,"worktree","add","--orphan","-b",label,label)
        else:
            folder.mkdir()
        branch.work=folder
        branch.inputs=folder/"inputs"
        branch.references=folder/"references"
        for p in src.work.rglob("*"):
            if p.is_symlink() or p.is_junction() or not p.resolve().is_relative_to(src.work.resolve()):
                raise ValueError("工作区含链接，不能复制。")
        shutil.copytree(src.work,folder,dirs_exist_ok=True)
        self.trees[key]=(label,branch)
        return {"path":"worktrees/"+label,"git":bool(git)}

    def ask(self,args):
        items=[]
        for q in args["questions"][:6]:
            if isinstance(q,str):q={"question":q}
            options=[text(o["label"] if isinstance(o,dict) else o,200) for o in q.get("options",[])[:8]]
            items.append(dict(question=text(q["question"],500),options=options))
        if not items:raise ValueError("问题列表为空。")
        deadline=time.time()+max(1,min(int(args.get("timeout",300)),1800))
        with self.lock:
            self.question=dict(id=uuid.uuid4().hex,questions=items,deadline=deadline,status="waiting")
            self.publish()
        while self.question["status"]=="waiting":
            self.run.cancel.wait(.12)
            with self.lock:
                if self.question["status"]!="waiting":break
                if self.run.cancel.is_set() or I.has_pending(self.t):self.question["status"]="interrupted"
                elif time.time()>=deadline:self.question["status"]="timeout"
                self.publish()
        return self.question

    def respond(self,args):
        with self.lock:
            q=self.question
            if not q or q["id"]!=args.get("id") or q["status"]!="waiting" or time.time()>=q["deadline"]:
                raise ValueError("问题已过期。")
            if args.get("skip"):q["status"]="skipped"
            else:
                answers=[text(a,2000) for a in args["answers"]]
                if len(answers)!=len(q["questions"]):raise ValueError("请回答全部问题或跳过。")
                q.update(status="answered",answers=answers)
            self.publish()


    def command(self,name,a,key):
        if key!="main" and name not in ("SendMessage","ListAgents"):
            raise ValueError("子任务只能查看成员和发消息。")
        if self.plan and name not in ("ListAgents","TaskList","TaskOutput","TaskGet","TaskStop","TodoWrite","ExitPlanMode","AskUserQuestion","CronList"):
            raise ValueError("规划期间禁止执行，请先退出规划模式。")
        if name in ("Task","Agent","TaskCreate"):return {"id":self.launch(a)}
        if name=="Workflow":return [self.launch(x) for x in a["tasks"][:12]]
        if name in ("ListAgents","TaskList"):
            return [{k:r[k] for k in ("id","role","status","stage","prompt")} for r in list(self.jobs.values())]
        if name=="SendMessage":
            target=a.get("to",a.get("recipient"))
            msg=text(a.get("message") or a.get("content"),2000)
            with self.lock:
                if target not in self.box or len(self.history)>=60:raise ValueError("成员不存在或消息数已达上限。")
                self.history.append(dict(sender=key,to=target,message=msg))
                self.box[target].append(key+"："+msg)
                if target!="main" and self.jobs[target]["status"]=="completed":
                    self.launch(dict(resume=target,prompt="根据新消息继续，直接交付结果。"))
            return "已发送"
        if name.startswith("Task"):
            target=a.get("id") or a.get("taskId")
            row=self.jobs[target]
            if name=="TaskStop" or (name=="TaskUpdate" and a.get("status") in ("cancelled","stopped","deleted")):
                if row["status"] in ("queued","running"):
                    self.tokens[target].event.set()
                    row["status"]="stopping"
                elif row["status"]=="pending":row["status"]="stopped"
            elif name=="TaskUpdate":
                update=a.get("prompt") or a.get("description") or a.get("note")
                if update:
                    row["note"]=text(update)
                    if row["status"]=="pending":row["prompt"]=row["note"]
                    elif row["status"] in ("queued","running"):self.box[target].append("任务更新："+row["note"])
                status=a.get("status")
                if status in ("running","in_progress") and row["status"] not in ("running","queued"):
                    return self.launch(dict(resume=target,prompt=update or row["prompt"]))
                if status=="completed" and row["status"]!="completed":
                    raise ValueError("任务须在实际交付后才可标记完成。")
            elif name=="TaskOutput" and a.get("wait",True) and target in self.futures:
                until=time.monotonic()+min(180,max(0,float(a.get("timeout",60))))
                while not self.futures[target].done() and time.monotonic()<until:
                    coordination.check(self.run.cancel)
                    time.sleep(.05)
            return dict(row)
        if name=="TodoWrite":
            todos=[]
            for item in a["todos"][:60]:
                status=item.get("status","pending")
                if status not in ("pending","in_progress","completed"):raise ValueError("无效的待办状态。")
                todos.append(dict(content=text(item["content"],400),status=status))
            self.todos=todos
            return todos
        if name in ("EnterPlanMode","ExitPlanMode"):
            if name=="EnterPlanMode" and any(not f.done() for f in self.futures.values()):
                raise ValueError("请先等待或停止执行中的任务。")
            self.plan=name=="EnterPlanMode"
            return dict(plan=self.plan)
        if name=="EnterWorktree":
            if self.run.toolkit.mode=="readonly":raise ValueError("只读模式不创建工作副本。")
            return self.branch(key)
        if name=="ExitWorktree":return "独立副本已保留于 worktrees/"+self.trees.pop(key)[0]
        if name=="AskUserQuestion":return self.ask(a)
        if name.startswith("Cron"):
            with self.lock:return schedule.edit(self.t,name,a)
        raise ValueError("未知操作。")

    def call(self,name,args,stage,key="main"):
        try:
            coordination.check(self.run.cancel)
            if not self.run.toolkit.enabled or self.closed:raise ValueError("工具已关闭。")
            if name not in TOOLS:
                if self.plan and name not in toolkit.READ_TOOLS+("data_profile",):
                    raise ValueError("只读规划阶段禁止执行或写入。")
                if key!="main" and name not in (*toolkit.READ_TOOLS,"data_profile","scholar_search"):
                    raise ValueError("后台成员只能读取、检索和核验，执行操作交回主流程。")
                kit=self.trees.get(key,("",self.run.toolkit))[1]
                if name=="scholar_search":
                    with self.search_lock:return kit.invoke(name,args,stage,key)
                return kit.invoke(name,args,stage,key)
            value=self.command(name,args,key)
            result=dict(ok=True,output=json.dumps(value,ensure_ascii=False)[:18000])
        except E.Stopped:raise
        except Exception as exc:result=dict(ok=False,output=str(exc)[:320])
        with self.lock:
            self.audit.append(dict(name=name,actor=key,ok=result["ok"],at=time.time()))
            self.publish()
        return result
