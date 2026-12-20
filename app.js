'use strict'
const $=s=>document.getElementById(s),esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const paths={
 api:'M8 6H6a4 4 0 0 0 0 8h3m5 4h4a4 4 0 0 0 0-8h-3M8 12h8',
 globe:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2c6 6 6 14 0 20-6-6-6-14 0-20',
 sliders:'M3 7h3m4 0h11M3 17h10m4 0h4M10 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0m7 10a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
 plus:'M12 5v14M5 12h14',cube:'M12 2 3 7v10l9 5 9-5V7L12 2ZM3 7l9 5 9-5M12 12v10M7.5 4.5l9 5',monitor:'M3 4h18v13H3zM12 17v4M8 21h8M6 8l3 2-3 2M11 12h4',help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 5 2l-2 2v1M12 17h.1',folder:'M3 5h7l2 2h9v13H3zM3 10h18',file:'M6 3h8l4 4v14H6zM14 3v5h4M9 12h6M9 16h4',send:'M12 20V4M5 11l7-7 7 7',stop:'M6 6h12v12H6z',del:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7',export:'M12 3v12M7 10l5 5 5-5M4 15v5h16v-5',panel:'M3 4h18v16H3zM14 4v16',x:'M6 6l12 12M6 18 18 6',edit:'M15 5l4 4M4 20l4-1L21 6l-4-4L4 15z',refresh:'M20 10a8 8 0 1 0-1 7M20 4v6h-6',copy:'M8 8h12v13H8zM4 16V4h11',chat:'M3 4h18v13H9l-5 4V4',plan:'M5 5h14v5H5zM3 16h7v5H3zM14 16h7v5h-7zM12 10v3M6 16v-3h12v3',star:'M12 2l3 7 7 3-7 3-3 7-3-7-7-3 7-3z',clip:'M8 13l7-7a3 3 0 1 1 4 4L9 20a5 5 0 0 1-7-7L14 1M6 16l10-10',flow:'M4 5h6v5H4zM14 14h6v5h-6zM10 7h3a2 2 0 0 1 2 2v5M7 10v4a2 2 0 0 0 2 2h5',terminal:'M3 5h18v14H3zM7 9l3 3-3 3M13 15h4',tool:'M14.7 6.3a4 4 0 0 0-5.4 5.4L4 17v3h3l5.3-5.3a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.4-.6-.6-2.4z'}
const ico=n=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[n]+'"/></svg>'
const EFFORT_LABEL={off:'Off',low:'Low',medium:'Medium',high:'High',xhigh:'xhigh',max:'Max',ultra:'Ultra',persistent:'Persistent'}
const DS_EFFORT_NAMES={auto:'自动（按任务判断）',off:'Off（不思考）',low:'Low（低）',high:'High（高）',max:'Max（最高）'}
const GPT_EFFORT_NAMES={auto:'自动（按任务判断）',low:'Low（低）',medium:'Medium（中）',high:'High（高）',xhigh:'xhigh（很高）',max:'Max（最高）',ultra:'Ultra（极限）',persistent:'Persistent（持久）'}
const effortLabel=v=>EFFORT_LABEL[String(v||'').toLowerCase()]||String(v||'')
const settingLabel=(v,auto='自动')=>!v||v==='auto'?auto:effortLabel(v)
function messageMeta(m,ds){
 const raw=m.effort||(ds?(m.low===true?'low':m.low===false?'max':''):(m.who==='GPT'?'xhigh':''))
 const eff=effortLabel(raw)
 return esc(m.model||m.usage?.model||(ds?'DeepSeek Flash':''))+(eff?' · '+esc(eff):'')
}
document.querySelectorAll('[data-i]').forEach(el=>el.innerHTML=ico(el.dataset.i))
for(const [k,v] of Object.entries({export:'export',del:'del',attach:'clip',side:'panel',close:'x',hide:'panel'}))$(k).innerHTML=ico(v)
const key=location.hash.slice(1)||sessionStorage.keyDesk
sessionStorage.keyDesk=key;history.replaceState(null,'','/')
let projectScope='none',authorizedRoot='';
let visibleRows=75;let id='',t=null,metrics={},busy=false,mode='auto',library=[],chosen=[],lastFeed='',draft={},epoch=0,lastRea=null
const sending=new Set()
const editor=$('msg')
let pendingWorkflow=null,wfList=[],wfDraft=null,wfSel=null,wfTab='natural',wfNotice='',wfBusy=false,wfNatural='',wfSeq=0
let toolInfo=null,toolSel='',toolArgs='{}',toolResult='',toolBusy=false
let uiLang='zh',replyLang='auto'
let seenUiRevision='',updatePending=false,pendingReloadDraft=null
try{pendingReloadDraft=JSON.parse(sessionStorage.getItem('tolunce-reload-draft')||'null')}catch(e){}
if(pendingReloadDraft&&pendingReloadDraft.id)id=pendingReloadDraft.id
let goalSelected=false
const openCards=new Set()
document.addEventListener('toggle',e=>{const d=e.target;if(d&&d.matches&&d.matches('details.chat-card')&&d.dataset.card)openCards[d.open?'add':'delete'](d.dataset.card)},true)
const dialog=document.querySelector('dialog')
let panelChoice=null
const narrow=matchMedia('(max-width:1020px)')
function syncPanel(){
 const open=panelChoice??(!narrow.matches&&!document.body.classList.contains('empty'))
 document.body.classList.toggle('closepanel',!open)
 $('side').setAttribute('aria-expanded',String(open))
}
narrow.addEventListener('change',()=>{panelChoice=null;syncPanel()})
function note(s){if(dialog.open&&$('warning')){$('warning').textContent=s;return}$('toast').innerText=s;$('toast').style.display='block';clearTimeout(note.tm);note.tm=setTimeout(()=>$('toast').style.display='none',4000)}
async function api(op,o={}){let r=await fetch('/api',{method:'POST',headers:{'X-Desk':key,'Content-Type':'application/json'},body:JSON.stringify({op,id,...o})});if(r.status===403)throw Error('请从桌面快捷方式重新打开');let j=await r.json();if(j.error)throw Error(j.error);return j.result}
window.onunhandledrejection=e=>note(e.reason.message)
const time=(ts,day=false)=>ts?new Date(ts*1000).toLocaleString('zh-CN',{...(day?{month:'numeric',day:'numeric'}:{}),hour:'2-digit',minute:'2-digit',hour12:false}):'—'
function meter(n,c){return '<div class="meter"><div style="width:'+Math.max(0,Math.min(100,n||0))+'%;background:'+c+'"></div></div>'}
function stats(m){
 let html=''
 for(let i=0;i<2;i++){let r=m.limits?.[i],n=r?Math.round(100-r.usedPercent):null
 let w=r?.windowDurationMins||[300,10080][i]
 html+='<div title="重置 '+time(r?.resetsAt,true)+' · 更新 '+time(m.qtime)+'">'+'GPT · '+(w===10080?'每周':w/60+' 小时')+'剩余<b>'+(n===null?'—':n+'%')+'<small>'+(m.quotaError?'待刷新':r?.resetsAt?time(r.resetsAt,!!i)+' 重置':'')+'</small></b>'+meter(n,'#00aa9e')+'</div>'}
 const stale=m.balanceError||!m.btime||Date.now()/1000-m.btime>180
 html+='<div title="DS · '+time(m.btime,true)+'">DS 余额<b>'+(m.balance==null?'—':(m.currency=='CNY'?'¥':esc(m.currency))+' '+Number(m.balance).toFixed(4))+'<small>'+(stale?'待同步':time(m.btime))+'</small></b></div>'
 for(let [k,v] of [['CPU','cpu'],['GPU','gpu'],['内存','ram']])html+='<div title="'+esc(v==='gpu'?m.gpuName:k)+'">'+k+'<b>'+(m[v]==null?'—':m[v]+'%')+'</b>'+meter(m[v],m[v]>85?'#f28070':'#50aac0')+'</div>'
 html+='<button data-a="refresh" title="刷新监控">'+ico('refresh')+'</button>'
 set('stats',html);const running=(m.vms||[]).filter(x=>x.state==='运行中').length;$('vmCount').innerText=running?running+(uiLang==='en'?' online':' 台运行中'):''
}
const set=(k,v)=>{let x=$(k);if(x._h!==v){x.innerHTML=v;x._h=v}}
function formatted(s){return esc(s).split(String.fromCharCode(96).repeat(3)).map((x,i)=>i%2?'<pre>'+x+'</pre>':x.replace(/\*\*([^\n]+?)\*\*/g,'<b>$1</b>')).join('')}
function chatMascot(m,last,busy,status){
 if(!['GPT','DS'].includes(m.who))return '<div class="mark">✓</div>'
 const text=(m.text||'').trim(), active=last&&busy&&m.partial
 const pose=active?(text?'typing':'thinking'):m.partial?'sleep':
  /^(需修改|异常|失败)|未通过校验/.test(text)?'frustrated':
  /^(你好|您好|嗨|Hello|Hi\b|早上好|晚上好)/i.test(text)?'wave':
  /^(晚安|休息|已暂停|已停止)/.test(text)?'sleep':
  /^(发现|警告|注意|意外)/.test(text)?'surprised':
  /^(已验证|验证通过|自测通过)/.test(text)?'smug':
  /^(已写入|审查通过|已完成|成功)/.test(text)?'success':
  /^(推荐方案|分工方案|定位文件|分析思路)/.test(text)?'thinking':'idle'
 const animate=active||last&&pose!=='idle'&&Date.now()/1000-m.at<5
 return '<span aria-hidden="true" class="mark mascot '+m.who.toLowerCase()+'-'+pose+(animate?' motion':'')+'"></span>'
}
function waitingMascot(step){
 if(!step)return ''
 const who=step.who||'', title=step.title||''
 if(who.includes('GPT')&&who.includes('DS')){
  const hour=new Date().getHours()
  const pose=/争议|分歧|讨论|辩论/.test(title)?'debate':/完成|交付成功/.test(title)?'celebration':/欢迎|问候/.test(title)?'hello':hour>=23||hour<6?'night_shift':'collaborating'
  return '<span aria-hidden="true" class="mark mascot motion duo-'+pose+'"></span>'
 }
 if(!['GPT','DS'].includes(who))return ''
 return chatMascot({who,partial:true,text:step.received||/生成补丁|编写|起草|生成回复/.test(title)?'…':''},true,true,'进行中')
}
const CARD_LABEL={running:'运行中',ok:'通过',warn:'留意',error:'失败',pending:'待复核',needs_changes:'需修改',applied:'已写入',approved:'已复核'}
function cardChip(status){return '<span class="cardStatus '+esc(status||'')+'">'+esc(CARD_LABEL[status]||status||'')+'</span>'}
function eventHTML(e){
 if(e.type==='edit'){
  const diff=(e.diff||'').split('\n').map(line=>{
   let cls=line.startsWith('+++')||line.startsWith('---')?'file':line.startsWith('+')?'add':line.startsWith('-')?'del':line.startsWith('@@')?'hunk':'ctx'
   return '<span class="dl '+cls+'">'+esc(line||' ')+'</span>'
  }).join('')
  const stats='<span class="cardStat add">+'+Number(e.added||0)+'</span><span class="cardStat del">-'+Number(e.removed||0)+'</span>'
  return '<div class="chatEvent"><details class="chat-card edit" data-card="'+esc(e.id||'')+'" '+(openCards.has(e.id)?'open':'')+'>'+
   '<summary><span class="cardIcon">'+ico('edit')+'</span><span class="cardHead"><b>'+esc(e.title||('编辑 '+(e.path||'')))+'</b><small>'+esc(e.path||'')+'</small></span>'+cardChip(e.status)+stats+'</summary>'+
   '<div class="cardBody"><p>'+esc(e.summary||'')+'</p><pre class="diffView">'+diff+'</pre></div></details></div>'
 }
 const lines=(e.lines||[]).map(l=>'<div>'+esc(l)+'</div>').join('')||'<div class="muted">等待日志…</div>'
 return '<div class="chatEvent"><details class="chat-card log" data-card="'+esc(e.id||'')+'" '+(openCards.has(e.id)?'open':'')+'>'+
  '<summary><span class="cardIcon">'+ico('terminal')+'</span><span class="cardHead"><b>'+esc(e.title||'运行日志')+'</b><small>'+(e.lines||[]).length+' 行</small></span>'+cardChip(e.status)+'</summary>'+
  '<div class="cardBody logView">'+lines+'</div></details></div>'
}
function messageHTML(m,i,total,status){
 const mine=m.who==='我',ds=m.who==='DS',wf=!!m.workflow&&!mine
 const name=m.persona||m.who
 return '<div class="message '+(mine?'mine ':'')+(wf?'wf '+(ds?'wf-ds':'wf-gpt'):'')+'" data-who="'+esc(m.who)+'">'+
  (mine?'':'<div class="meta">'+chatMascot(m,i===total-1,busy,status)+esc(name)+(m.persona?'<span class="roleChip">'+esc(m.who)+'</span>':'')+'<small>'+messageMeta(m,ds)+'　'+time(m.at)+'</small></div>')+
  '<div class="bubble">'+formatted(m.text||'')+'</div>'+
  (m.partial?'<span class="waiting">'+(busy?'处理中…':'已中断')+'</span>':!mine?'<button class="mini" data-a="copy" data-v="'+i+'">'+ico('copy')+'复制</button><button class="mini" data-a="toSSH" data-v="'+i+'">SSH 草稿</button>':'')+'</div>'
}
function showFeed(x){
 const avatarStep=x.steps.find(step=>step.state==="进行中")
 const avatarWho=[avatarStep?.who,avatarStep?.title,!!avatarStep?.received,Date.now()/1000-x.messages.at(-1)?.at<5]
 let hash=JSON.stringify([x.id,x.messages,x.events,x.error,x.status,x.goalRun,x.workflowRun?.status,x.workflowRun?.current,avatarWho]);if(hash===lastFeed)return;lastFeed=hash
 const s=$('scroll'),near=s.scrollHeight-s.scrollTop-s.clientHeight<100||s.dataset.id!==id
 s.dataset.id=id
 const timeline=(x.messages||[]).map((m,i)=>({at:m.at||0,kind:'m',m,i})).concat((x.events||[]).map(e=>({at:e.at||0,kind:'e',e}))).sort((a,b)=>a.at-b.at)
 let h=timeline.map(o=>o.kind==='e'?eventHTML(o.e):messageHTML(o.m,o.i,x.messages.length,x.status)).join('')
 if(busy&&!x.messages.at(-1)?.partial)h+='<div class="waiting">'+waitingMascot(avatarStep)+x.status+'…</div>'
 if(!busy&&!x.goalRun&&x.route==='handoff'&&['异常','已停止','已中断','方案就绪'].includes(x.status)&&(x.checkpoint||x.error?.includes('INCOMPLETE'))){
  const verb=x.messages.findLast(m=>m.who==='我')?.write?' · 审查通过后写入':''
  h+='<button class="primary" data-a="resumePatch">'+(x.checkpoint?'按方案继续':'重新定位并继续')+verb+'</button>'
 }
 if(x.error)h+='<div class="error bad">'+esc(x.error)+' <button data-a="reuse">恢复草稿</button></div>'
 $('feed').innerHTML=h
 document.body.classList.toggle('empty',!h)
 syncPanel()
 if(near||x.messages.at(-1)?.who==='我')s.scrollTop=s.scrollHeight
}
function gptRecoveryHTML(x){
 const on=!!x.gptAutoResume, st=x.gptAutoState||{}
 const status={waiting:'等待 GPT 额度恢复',queued:'已排队，等待 DS 整理进度',running:'DS 正在整理进度',done:'GPT 已继续处理',stopped:'已停止，重新开启可重试',error:'续接失败 · '+(st.message||'未知错误'),goal_managed:'持续目标会自行恢复'}
 let detail=x.goalRun?'持续目标会自行恢复':on?(status[st.phase]||'保持应用运行，DS 会整理进度交给 GPT。'):''
 if(on&&st.resetAt&&st.phase==='waiting')detail+=' · '+time(st.resetAt,true)
 return '<div class="recoveryBox"><button class="recoveryOpt" type="button" data-a="gptAutoResume" data-v="'+(on?'0':'1')+'" aria-pressed="'+on+'" '+(x.goalRun?'disabled':'')+' title="保持应用运行，额度恢复后由 DS 整理进度，GPT 继续处理。"><span class="recoveryText"><b>GPT 额度恢复后继续</b>'+(detail?'<small>'+esc(detail)+'</small>':'')+'</span><span class="toggle" aria-hidden="true"></span></button></div>'
}
let liveSwitch=false

const EN={
 "新建任务": "New task",
 "任务列表": "Tasks",
 "工作流": "Workflows",
 "工具箱": "Tools",
 "技能库": "Skills",
 "虚拟机": "Virtual machines",
 "使用说明": "Help",
 "本地服务在线": "Local service online",
 "正在连接": "Connecting…",
 "请从桌面重新打开": "Reopen from the desktop shortcut",
 "请从桌面快捷方式重新打开": "Reopen from the desktop shortcut",
 "语言设置": "Language settings",
 "界面语言": "Interface language",
 "回复语言": "Reply language",
 "跟随输入（自动）": "Follow input (auto)",
 "跟随输入": "Follow input",
 "保存并刷新": "Save and reload",
 "界面与回复语言": "Interface & reply language",
 "模型回复语言": "Reply language",
 "保存后页面会刷新。回复语言适用于所有 GPT 和 DS 任务。": "Saving reloads the page. The reply language applies to all GPT and DS tasks.",
 "中文": "Chinese",
 "English": "English",
 "自动": "Auto",
 "协作": "Team",
 "手动": "Manual",
 "目标": "Goal",
 "项目与权限": "Project access",
 "技能": "Skills",
 "完全访问": "Full access",
 "选择本轮图片": "Choose image for this turn",
 "更改图片": "Change image",
 "发送": "Send",
 "停止任务": "Stop task",
 "刷新监控": "Refresh metrics",
 "项目文件": "Project files",
 "关联项目": "Link project",
 "打开目录": "Open folder",
 "解除关联": "Unlink",
 "本任务用量": "Task usage",
 "方案与进度": "Plan & progress",
 "执行进度": "Progress",
 "本地判断分工": "Local routing",
 "生成回复": "Generate reply",
 "项目交付包": "Deliverable packages",
 "查看 ZIP": "View ZIP",
 "查看进度": "View progress",
 "打开新项目": "Open new project",
 "继续目标": "Continue goal",
 "持续目标 · 第 ": "Goal · round ",
 " 轮": "",
 "任务评估：": "Assessment: ",
 "已检索 ": "Indexed ",
 " 个源码文件": " source files",
 "等待响应": "waiting for response",
 "已接收 ": "received ",
 " 字符": " chars",
 " 秒": " s",
 "本地判断": "local assessment",
 "按需分工": "on demand",
 "每周剩余": "Weekly remaining",
 "小时剩余": "h remaining",
 "每周": "Weekly",
 "小时": "h",
 "剩余": " left",
 "重置": "reset",
 "待刷新": "pending",
 "待同步": "pending",
 "上次 ": "last ",
 "内存": "Memory",
 "进行中": "in progress",
 "排队中": "queued",
 "已完成": "Done",
 "需修改": "Needs revision",
 "已停止": "Stopped",
 "异常": "Error",
 "待开始": "Not started",
 "待审查": "Pending review",
 "目标等待": "Goal waiting",
 "已中断": "Interrupted",
 "停止中": "Stopping",
 "删除任务": "Delete task",
 "导出对话": "Export chat",
 "选择项目文件夹": "Choose project folder",
 "刷新": "Refresh",
 "继续": "Continue",
 "取消": "Cancel",
 "关闭": "Close",
 "复制": "Copy",
 "SSH 草稿": "SSH draft",
 "选中的任务": "Selected task",
 "技能已选": "Skills selected",
 "重启应用后可在运行中切换模型": "The running service is older; restart the workbench to enable live switching",
 "GPT 规划 → DS 执行 → GPT 验收": "GPT plans → DS executes → GPT reviews",
 "默认": "default",
 "自动判断": "Auto",
 "语言": "Language",
 "；可取消后再次勾选重试。": "; toggle off then on to retry.",
 " 预计 ": " expected ",
 " 恢复。": " recovery.",
 "未知错误": "unknown error",
 "外部": "External",
 "API 模型": "API models",
 "外部模型": "External model",
 "未选择外部模型": "No external model selected",
 "外部 API 模型": "External API model",
 "API 模型设置": "API model settings",
 "保存 API 配置": "Save API settings",
 "帮助": "Help",
 "模型设置": "Model settings",
 "任务内容": "Task text",
 "任务详情": "Task details",
 "重命名任务": "Rename task",
 "收起详情": "Hide details",
 "发送前请移除敏感信息": "Remove sensitive information before sending",
 "Enter 发送　 Shift + Enter 换行": "Enter to send　Shift + Enter for a new line",
 "持续目标": "Goal",
 "多轮运行会持续消耗额度": "Each round uses quota",
 "GPT 额度恢复后继续": "Resume when GPT quota resets",
 "保持应用运行，额度恢复后由 DS 整理进度，GPT 继续处理。": "Keep the app running. After the quota resets, DS summarizes progress and GPT resumes.",
 "用量 · Tokens": "Token usage",
 "运行中": "Running",
 "DS 余额": "DS balance",
 "导入 UTF-8 文本": "Import UTF-8 text",
 "输入任务或粘贴文本": "Enter a task or paste text",
 "新任务": "New task",
 "发送后自动继续多轮，会持续消耗额度": "Run multiple rounds using quota",
 "停止目标": "Stop goal",
 "撤销本机模型授权": "Revoke access",
 "本机模型权限": "Local models",
 "允许调用本机模型": "Allow local models",
 "授权后可查找和调用本机模型。": "Allow discovery and use of local models.",
 "GPT 思考深度": "GPT reasoning",
 "DS 思考深度": "DS reasoning",
 "选择「自动判断」时，思考深度随任务调整。": "Auto adjusts reasoning to the task.",
 "下一条消息": "Next message",
 "仅用于当前任务，下次发送时生效": "Applies to the next message in this task",
 "待授权": "Not allowed",
 "已授权": "Allowed",
 "保存": "Save",
 "GPT 模型": "GPT model",
 "DS 模型": "DS model",
 "使用 Codex 默认模型": "Codex default",
 "清除已保存的密钥": "Remove saved key",
 "模型名称": "Model names",
 "每行一个，或用逗号分隔": "One per line or comma-separated",
 "已保存，留空不改": "Leave blank to keep saved key",
 "输入 API Key": "Enter API key",
 "保存配置": "Save settings",
 "完全权限": "Full access",
 "虚拟机与 SSH": "Virtual machines & SSH",
 "保存并选用": "Save and use",
 "文字描述": "Description",
 "流程图": "Flowchart",
 "我的工作流": "My workflows",
 "输入持续目标": "Describe the goal",
 "项目目录": "Project folder",
 "选择文件夹": "Choose folder",
 "访问范围": "Access",
 "保存权限": "Save access",
 "尚未选择文件夹": "No folder selected",
 "仅对话": "Chat only",
 "仅检索": "Read only",
 "审查通过后写入": "Write after review",
 "完全访问 · 持续生效": "Full access · ongoing",
 "本地工具箱": "Local tools",
 "切换模型": "Model settings",
 "本机模型": "Local model",
 "恢复草稿": "Restore draft",
 "停止": "Stop",
 "单次检索或写入后，恢复手动权限。": "One-time access resets after use.",
 "手动权限": "Manual access",
 "审后写入": "Write after review",
 "任务分工": "Assignment",
 "运行模式": "Mode",
 "后续调用": "Next call",
 "仅 GPT": "GPT only",
 "仅 DeepSeek": "DeepSeek only",
 "GPT 与 DS 分工": "Team",
 "下次调用生效": "Applies to the next call",
 "撤回修改": "Undo edits",
 "撤回": "Undo",
 "执行远程命令": "Run remote command",
 "执行命令": "Run command",
 "允许": "Allow",
 "删除工作流": "Delete workflow",
 "删除": "Delete",
 "打开终端": "Open terminal",
 "打开": "Open",
 "挂起": "Suspend",
 "启动": "Start",
 "获取 IP": "Get IP",
 "静态检查无法判断程序运行时的行为。": "Static checks cannot determine runtime behavior.",
 "插入草稿": "Insert into draft",
 "自动或协作模式可按项目名读取文件。修改经 GPT 审查后写入。": "Auto and Team can read files by project name. GPT reviews edits before writing.",
 "保留目录，本轮只使用对话材料。": "Keep the folder linked and use chat content only.",
 "DS 查找文件并标注行号，GPT 复核结论。": "DS finds files and cites lines. GPT reviews the findings.",
 "DS 提交修改，GPT 审查通过后写入并备份。": "DS proposes changes. Write and back up after GPT review.",
 "DS 会收到路径和代码摘录，GPT 会收到需求、引用或完整补丁及检查结果。": "DS receives paths and code excerpts. GPT receives the request, quotes or full patch, and check results.",
 "密钥保存在本机 DualDeskData/providers.json。保存后，在「模型设置」里选择外部模型。": "Keys are saved locally in DualDeskData/providers.json. Select an external model in Model settings.",
 "使用当前 Windows 账号执行，无需逐次确认。调用会记入对话，结果可能发送给模型。": "Runs as the current Windows user without further prompts. Calls are logged in chat. Results may be sent to the model.",
 "本机开启期间": "While running",
 "最近项目": "Recent projects",
 "新建": "New",
 "暂无工作流": "No workflows",
 "分工和复核规则": "Assignments and review rules",
 "用 GPT 生成流程图": "Generate with GPT",
 "生成后可编辑节点。": "You can edit the nodes afterwards.",
 "导入 ZIP": "Import ZIP",
 "最多选 3 项。只读取说明，不自动运行脚本和插件。": "Select up to 3. Only instructions are read. Scripts and plugins do not run automatically.",
 "搜索技能、说明或路径": "Find skills, descriptions or paths",
 "全部来源": "All sources",
 "REA 文件检查": "REA file check",
 "首次连接请核对主机指纹。远程执行需免密登录，请先核对命令。输出不会自动发给模型。": "Verify the host fingerprint on first connection. Remote commands require passwordless login. Check the command before running. Output is not sent automatically to a model.",
 "SSH 终端": "SSH terminal",
 "将输出插入草稿": "Insert output into draft",
 "尚未连接": "Not connected",
 "端口": "Port",
 "SSH 别名或 user@IP": "SSH alias or user@IP",
 "查看": "View",
 "选用": "Use",
 "下一步": "Next"
}
const I18N_KEYS=Object.keys(EN).sort((a,b)=>b.length-a.length)
const I18N_SKIP='.confirmBox,#tags,#console,#cmd,#taskName,#warning,#feed,#list,#rename,#scroll,#chosenRoot,#recentRoots,#project p,#modal pre,#modal textarea,.taskName,.wfNode b,.wfItem b,.wfInspector textarea,#results p,#results b,.proposal code,script,style'
function trText(s){if(uiLang!=='en'||typeof s!=='string'||!s)return s;let o=s;for(const k of I18N_KEYS){if(o.includes(k))o=o.split(k).join(EN[k])}return o}
function translateChrome(){
 if(uiLang!=='en')return
 const walk=(el)=>{
  if(el.nodeType===3){const s=el.nodeValue,t=trText(s);if(t!==s)el.nodeValue=t;return}
  if(el.nodeType!==1||el.matches(I18N_SKIP))return
  for(const a of ['placeholder','title','aria-label']){if(el.hasAttribute(a)){const s=el.getAttribute(a),t=trText(s);if(t!==s)el.setAttribute(a,t)}}
  for(const c of el.childNodes)walk(c)
 }
 walk(document.body)
 $('languageLabel').textContent='Language'
}

async function openApiModels(){
 let data;try{data=await api('externalConfig')}catch(e){return note(e.message||String(e))}
 let html='<p class="muted">密钥保存在本机 DualDeskData/providers.json。保存后，在「模型设置」里选择外部模型。</p>'
 for(const p of data.providers){
  const k='api-key-'+p.id,b='api-base-'+p.id,m='api-models-'+p.id,c='api-clear-'+p.id
  html+='<section class="apiProvider" data-api="'+esc(p.id)+'"><h4>'+esc(p.label)+'</h4>'+'<label class="modelField"><span>API Key</span><input id="'+k+'" type="password" autocomplete="off" placeholder="'+(p.hasKey?'已保存，留空不改':'输入 API Key')+'"></label>'+'<label class="modelField"><span>Base URL</span><input id="'+b+'" type="text" value="'+esc(p.baseUrl)+'" placeholder="'+esc(p.defaultBaseUrl)+'"></label>'+'<label class="modelField"><span>模型名称</span><textarea id="'+m+'" rows="2" placeholder="每行一个，或用逗号分隔">'+esc(p.modelsText)+'</textarea></label>'+(p.hasKey?'<label><input type="checkbox" id="'+c+'"> 清除已保存的密钥</label>':'')+'</section>'
 }
 html+='<div class="row saveRow"><button class="primary" id="saveApis">保存配置</button></div>'
 modal('API 模型设置',html)
 $('saveApis').onclick=async e=>{
  e.target.disabled=true
  try{
   const rows=[...document.querySelectorAll('.apiProvider')].map(sec=>{const id=sec.dataset.api;return {id,apiKey:sec.querySelector('input[type=password]').value,baseUrl:sec.querySelector('input[type=text]').value,modelsText:sec.querySelector('textarea').value,clearKey:!!sec.querySelector('input[type=checkbox]')?.checked}})
   await api('saveExternalConfig',{providers:rows});dialog.close();await sync();note('API 配置已保存')
  }catch(err){$('warning').textContent=err.message||String(err);e.target.disabled=false}
 }
}

function openLanguage(){
 const en=uiLang==='en'
 const title=en?'Language settings':'语言设置'
 const html='<div class="languagePanel"><label class="modelField"><span>'+ (en?'Interface language':'界面语言') +'</span><select id="uiLangPick"><option value="zh">中文</option><option value="en">English</option></select></label>'+'<label class="modelField"><span>'+ (en?'Model reply language':'模型回复语言') +'</span><select id="replyLangPick"><option value="auto">'+ (en?'Follow input (auto)':'跟随输入（自动）') +'</option><option value="zh">中文</option><option value="en">English</option></select></label>'+'<p class="muted">'+ (en?'Saving reloads the page. The reply language applies to all GPT and DS tasks.':'保存后页面会刷新。回复语言适用于所有 GPT 和 DS 任务。') +'</p><div class="row"><button class="primary" id="langSave">'+ (en?'Save and reload':'保存并刷新') +'</button></div></div>'
 modal(title,html);$('uiLangPick').value=uiLang;$('replyLangPick').value=replyLang
 $('langSave').onclick=async e=>{e.target.disabled=true;try{await api('setLanguage',{ui:$('uiLangPick').value,reply:$('replyLangPick').value});location.reload()}catch(err){$('warning').textContent=err.message||String(err);e.target.disabled=false}}
}
function render(d){
 liveSwitch=!!d.liveSwitch
 if(d.language){uiLang=d.language.ui==='en'?'en':'zh';replyLang=d.language.reply||'auto';document.documentElement.lang=uiLang==='en'?'en':'zh-CN';$('languageLabel').textContent=uiLang==='en'?'Language':'语言'}
 if(id!==d.current.id&&narrow.matches)panelChoice=null
 let x=t=d.current;id=x.id;metrics=d.metrics;stats(metrics)
 if(pendingReloadDraft&&pendingReloadDraft.id===id){if(!$('msg').value&&pendingReloadDraft.msg)$('msg').value=pendingReloadDraft.msg;if(pendingReloadDraft.draft)Object.assign(draft,pendingReloadDraft.draft);pendingReloadDraft=null;try{sessionStorage.removeItem('tolunce-reload-draft')}catch(e){}}
 $('live').innerText='本地服务在线';$('count').innerText=d.skillCount;$('num').innerText=d.tasks.length
 busy=['排队中','进行中','停止中'].includes(x.status);mode=x.mode;chosen=x.skills
 $('workflowCount').innerText=wfList.length||''
 set('list',d.tasks.map(a=>'<button data-a="switch" data-v="'+a.id+'" class="'+(a.id===id?'sel':'')+'" title="'+esc(a.title)+' · '+a.status+'">'+(a.status==='进行中'?'<em></em>':ico('chat'))+'<span>'+esc(uiLang==='en'&&a.title==='新任务'?'New task':a.title)+'</span></button>').join(''))
 set('rename','<span>'+esc(x.title)+'</span>'+ico('edit'));$('status').innerText=x.status;$('status').className=busy?'blue':x.error?'bad':x.status==='已完成'?'green':''
 if(uiLang==='en'&&x.title==='新任务')$('rename').querySelector('span').textContent='New task'
 if(authorizedRoot!==x.project){projectScope='none';authorizedRoot=''}
 $('scopeBadge').hidden=false;$('scopeBadge').classList.toggle('full',projectScope==='none'&&x.access!=='manual');$('scopeBadge').innerText=projectScope==='none'?(x.access==='manual'?'手动权限':'完全访问'):projectScope==='write'?'审后写入':'仅检索'
 updateSendButton()
 for(let n of ['pick','rename','del'])$(n).disabled=busy
 modes();showFeed(x)
 let a=x.steps,n=a.filter(s=>s.state==='已完成').length
 const autoInfo=(x.autoSkills||[]).length?'<p class="muted"><b>自动技能：</b>'+esc((x.autoSkills||[]).map(s=>s.name).join('、'))+'</p>':''
 const info=x.assessment
 const assessment=info?[info.source,{simple:'简单',medium:'中等',complex:'复杂'}[info.complexity]||info.complexity,info.why].filter(Boolean).join(' · '):''
 const routeName=info&&({ds:'DS',gpt:'GPT',team:'GPT + DS'}[info.outcome]||info.outcome)
 const assess=info?'<details class="assessment" '+($('progress').querySelector('.assessment[open]')?.dataset.task===id?'open':'')+' data-task="'+esc(id)+'"><summary>任务分工　'+esc(routeName||'')+'</summary><p class="muted">'+esc(assessment)+'</p></details>':''
 const canPlan=!x.goalRun&&x.project&&x.route==='handoff'&&!busy&&['异常','已停止','已中断','方案就绪','需修改'].includes(x.status)
 const proposal=x.proposal
 const planButton=canPlan?'<button class="block" data-a="previewPlan">'+(proposal?.planner==='GPT'?'用 GPT 重新规划':'用 GPT 规划')+'</button>':''
 const tasks=proposal?'<div class="proposal"><small>'+esc(proposal.planner||'DS')+' · 建议方案</small><b>'+esc(proposal.goal)+'</b><ol>'+proposal.actions.map(item=>
  '<li><strong>'+esc(item.title)+'</strong>'+(item.file?'<code>'+esc(item.file)+'</code>':'')+'<small>验收 · '+esc(item.check)+'</small></li>').join('')+'</ol>'+
  (proposal.missing?'<p>待确认 · '+esc(proposal.missing)+'</p>':'')+'</div>':''
 const stages=a.map((s,i)=>'<div class="step '+(s.state==='已完成'?'done':s.state==='进行中'?'run':'')+'"><span class="dot">'+(s.state==='已完成'?'✓':i+1)+'</span><div><strong>'+esc(s.title)+'</strong>'+(s.instruction?'<small class="detail">'+esc(s.instruction)+'</small>':'')+'<span class="chip">'+esc(s.who)+'</span><small>'+esc(s.state)+'</small></div></div>').join('')
 $('goal').innerText=x.goalRun?'停止目标':'持续目标'
 const hint=busy?(uiLang==='en'?'Write a draft while the task runs':'任务运行中，可先写下一条'):uiLang==='en'?(goalSelected?'Describe the goal':'Enter a task or paste text'):(goalSelected?'输入持续目标':'输入任务或粘贴文本')
 if(editor.placeholder!==hint)editor.placeholder=hint
 $('privacy').nextElementSibling.textContent=busy?(uiLang==='en'?'Send when the task finishes':'任务结束后可发送'):'Enter 发送　 Shift + Enter 换行'
 $('privacy').textContent=goalSelected||x.goalRun?'多轮运行会持续消耗额度':'发送前请移除敏感信息'
 $('goal').disabled=busy&&!x.goalRun
 $('goal').setAttribute('aria-checked',(x.goalRun||(!busy&&goalSelected))?'true':'false')
 $('goal').title=x.goalRun?'停止后不再开始下一轮':goalSelected?'发送后自动继续多轮，再次点击可取消':'发送后自动继续多轮，会持续消耗额度'
 const runningStep=x.steps.find(s=>s.state==='进行中')
 const elapsed=runningStep&&busy?Math.max(0,Math.floor(Date.now()/1000-(runningStep.started||x.started||Date.now()/1000))):0
 const liveStep=runningStep&&busy?'<p class="muted">'+esc(runningStep.who)+' '+esc(runningStep.effort||'')+' · '+elapsed+' 秒'+(runningStep.received?' · 已接收 '+runningStep.received+' 字符':' · 等待响应')+'</p>':''
 const goalInfo=x.goalRun?'<div class="proposal"><b>持续目标 · 第 '+x.goalRun.round+' 轮</b><p>'+esc(x.goalRun.question)+'</p>'+(!busy?'<button data-a="continueGoal">继续目标</button>':'')+'</div>':''
 const wr=x.workflowRun
 const wfInfo=wr?'<div class="proposal wfInfo"><b>工作流 · '+esc(wr.name||'')+'</b><p>'+esc(wr.tier==='simple'?'文字描述':'流程图')+' · 第 '+esc(wr.round||1)+' 轮'+(wr.status==='running'?' · 运行中':wr.status==='已完成'?' · 已完成':wr.status==='需修改'?' · 需修改':wr.status==='已停止'?' · 已停止':'')+'</p></div>':''
 const branches=(x.branches||[]).map((b,i)=>'<div class="proposal"><b>'+esc(b.title)+'</b><p>'+esc(b.evidence)+'</p><small>'+esc(b.check)+'</small><button data-a="openBranch" data-v="'+i+'">打开新项目</button><button data-a="openProgress" data-v="'+i+'">查看进度</button></div>').reverse().join('')
 const notice=(x.takeover?'<p class="chip">'+esc(x.takeover)+'</p>':'')+(x.packages?.at(-1)?.branchError?'<p>'+esc(x.packages.at(-1).branchError)+'</p>':'')
 set('progress',wfInfo+liveStep+notice+goalInfo+branches+planButton+assess+autoInfo+tasks+(a.length?'<div class="row"><b>执行进度 '+n+' / '+a.length+'</b></div>'+meter(100*n/a.length,'#00a99c')+stages:'')+(busy?'<button class="block bad" data-a="stop">停止任务</button>':''))
 set('gptRecovery',gptRecoveryHTML(x))
 set('project','<b>项目文件</b>'+(x.project?'<p class="muted">'+esc(x.project)+'</p>'+(x.indexedFiles!=null?'<small>已检索 '+x.indexedFiles+' 个源码文件</small><br>':'')+'<button class="mini" data-a="folder">打开目录</button><button class="mini" data-a="detach">解除关联</button>':'<button class="block" data-a="pick">'+ico('folder')+'关联项目</button>')+(x.changes.length?'<p>'+esc(x.changes.at(-1).files.join('、'))+'</p><button class="block" data-a="undo">撤回上一步文件修改</button>':''))
 if(x.packages?.length){
  const html=x.packages.slice().reverse().map((p,i)=>'<div class="packageRow"><span class="chip">'+esc(p.state)+'</span><small>'+Number(p.chars)+' 字符</small><button class="mini" data-a="package" data-v="'+esc(p.id)+'">查看 ZIP</button>'+(!i&&['待审查','可选复核'].includes(p.state)&&!busy?'<button class="block" data-a="resumeReview">'+(p.write?'继续审查并写入':p.state==='可选复核'?'请 GPT 复核':'继续审查')+'</button>':'')+'</div>').join('')
  set('deliveries','<b>项目交付包</b>'+html)
 }else set('deliveries','')
 let usage=['GPT','DS','LOCAL'].map(w=>{let f=x.messages.filter(m=>m.who===w&&m.usage);if(!f.length)return '';return '<div class="row"><span>'+w+' <small class="muted">'+f.length+' 次</small></span><b>'+f.reduce((v,m)=>v+(m.usage.totalTokens||0),0).toLocaleString()+'</b></div>'}).join('')
 set('usage',usage?'<b>用量 · Tokens</b>'+usage:'')
 set('tags',(pendingWorkflow?'<button class="chip wfChip" data-a="dropWorkflow" title="点击取消本次工作流">▶ 工作流 · '+esc(pendingWorkflow.name)+' ×</button>':'')+chosen.map((s,i)=>'<button class="chip blue" data-a="drop" data-v="'+s+'">'+esc(library.find(l=>l.id===s)?.name||'技能 '+(i+1))+' ×</button>').join(''))
 if(chosen.length&&!library.length)api('skills').then(l=>library=l)
 translateChrome()
 checkUiRevision(d)
}
function checkUiRevision(d){
 if(!d.uiRevision)return
 if(!seenUiRevision){seenUiRevision=d.uiRevision;return}
 if(d.uiRevision!==seenUiRevision){seenUiRevision=d.uiRevision;updatePending=true}
 if(updatePending&&!busy&&!sending.size&&!composing&&!document.querySelector('dialog[open]')){
  updatePending=false
  try{sessionStorage.setItem('tolunce-reload-draft',JSON.stringify({id,msg:$('msg').value,draft}))}catch(e){}
  location.reload()
 }
}
function modes(){let w=!busy&&!t.goalRun&&projectScope!=='none'
 document.querySelectorAll('[data-m]').forEach(el=>{el.classList.toggle('selected',el.dataset.m===(w?'team':mode));el.disabled=w})
 $('modelPicker').disabled=false
 $('pickImage').hidden=!(mode==='local'&&t.localModel==='florence-2-base')
 $('pickImage').innerText=t.picture?'更换图片 · '+t.picture.split(/[\\/]/).pop():'选择本轮图片'
 const depth=[t.gptEffort&&t.gptEffort!=='auto'?'GPT '+effortLabel(t.gptEffort):'',t.dsEffort&&t.dsEffort!=='auto'?'DS '+effortLabel(t.dsEffort):''].filter(Boolean).join(' / ')
 const labels={auto:depth,gpt:[t.gptModel, t.gptEffort!=='auto'&&effortLabel(t.gptEffort)].filter(Boolean).join(' · '),ds:[t.dsModel||'DeepSeek Flash',t.dsEffort!=='auto'&&effortLabel(t.dsEffort)].filter(Boolean).join(' · '),team:depth,local:t.localModel||'本机模型',external:t.extModel||'未选择外部模型'}
 $('explain').innerText=labels[w?'team':mode]||''
 if(busy&&!liveSwitch)$('explain').innerText='重启后可切换模型'
 else if((busy||t.goalRun)&&mode==='ds'&&t.route==='handoff')$('explain').innerText='暂存后需 GPT 复核'
 $('modelPicker').title=busy||t.goalRun?'下次调用生效':'模型设置'
 if(pendingWorkflow&&!busy&&!t.goalRun)$('explain').innerText=''
}

let pollTimer=null
function schedulePoll(){if(pollTimer)clearTimeout(pollTimer);pollTimer=setTimeout(poll,busy?360:2500)}
async function sync(){const n=++epoch;try{let d=await api('state');if(n===epoch)render(d)}catch(e){$('live').innerText='请从桌面重新打开'}finally{schedulePoll()}}
async function poll(){await sync()}
function focusEditor(){
 if(!document.querySelector('dialog[open]'))editor.focus({preventScroll:true})
}
function switchTo(k){
 if(narrow.matches||panelChoice===true)panelChoice=null
 draft[id]=editor.value
 id=k
 editor.value=draft[id]||''
 projectScope='none';authorizedRoot='';pendingWorkflow=null;goalSelected=false
 focusEditor()
 sync()
}
function updateSendButton(){
 const pending=sending.has(id)
 const btn=$('send')
 btn.disabled=pending
 btn.title=pending?(uiLang==='en'?'Sending…':'发送中…'):trText(busy?'停止':'发送')
 btn.setAttribute('aria-label',btn.title)
 btn.style.background=busy?'#c64c44':''
 set('send',pending?'…':ico(busy?'stop':'send'))
}
async function send(goal=false){
 focusEditor()
 const task=id
 if(!t||t.id!==task)return note(uiLang==='en'?'Waiting for the local service':'正在连接本地服务，请稍后再试')
 if(sending.has(task))return note(uiLang==='en'?'Sending…':'上一条正在发送')
 if(busy)return note(uiLang==='en'?'Send when the task finishes':'任务结束后可发送')
 const raw=editor.value,text=raw.trim()
 if(!text)return
 if(t.goalRun){
  const en=uiLang==='en'
  if(!await confirmAction(en?'End the current goal?':'结束当前持续目标？',en?'Sending this message ends the current goal. Changes already made will be kept.':'发送新消息会结束当前目标，已完成的修改会保留。',en?'End and send':'结束并发送',true))return
  if(task!==id||busy||editor.value!==raw)return
  focusEditor()
 }
 const request={id:task,text,goal,mode:!goal&&projectScope==='none'?mode:'team',skills:chosen,write:projectScope==='write',projectScope,authorizedRoot,workflowId:!goal&&pendingWorkflow?pendingWorkflow.id:undefined}
 sending.add(task)
 updateSendButton()
 // Clear only this submission, before the network wait. Subsequent typing is a new draft.
 editor.value=''
 delete draft[task]
 try{
  await api('send',request)
  if(id===task){
   projectScope='none';authorizedRoot='';goalSelected=false
  }
 }catch(error){
  // Keep the rejected message with its original task, even after switching chats.
  if(id===task){
   editor.setRangeText(raw+(editor.value?'\n':''),0,0,'preserve')
   if(editor.value===raw)editor.setSelectionRange(raw.length,raw.length)
  }else{
   draft[task]=raw+(draft[task]?'\n'+draft[task]:'')
  }
  note(error.message||String(error))
 }finally{
  if(id===task)await sync()
  sending.delete(task)
  if(id===task)updateSendButton()
 }
}
$('goal').onclick=async()=>{
 if(t?.goalRun){await api('stop');goalSelected=false;focusEditor();return sync()}
 if(busy)return
 goalSelected=!goalSelected;focusEditor();await sync()
}
$('send').onclick=async()=>{
 focusEditor()
 if(t&&id===t.id&&busy&&!sending.has(id)){await api('stop');return sync()}
 return send(goalSelected&&!t?.goalRun)
}
let composing=false
if(document.activeElement===document.body)focusEditor()
editor.oncompositionstart=()=>{composing=true}
editor.oncompositionend=()=>{composing=false}
editor.onkeydown=e=>{
 if(e.key!=='Enter'||e.shiftKey||e.isComposing||composing||e.keyCode===229)return
 e.preventDefault()
 if(!e.repeat)send(goalSelected&&!t?.goalRun)
}
$('new').onclick=async()=>switchTo(await api('new'))
document.onkeydown=e=>{if(e.ctrlKey&&e.key==='k'&&!document.querySelector('dialog[open]')){e.preventDefault();$('new').click()}}
function confirmAction(title,body,action,warning=false){
 const box=document.createElement('dialog')
 box.className='confirmBox'
 box.setAttribute('aria-labelledby','confirmTitle')
 box.innerHTML='<form method="dialog"><strong id="confirmTitle"></strong><p></p><div class="row"><button autofocus value="cancel"></button><button value="confirm" class="'+(warning?'danger':'primary')+'"></button></div></form>'
 box.querySelector('strong').textContent=trText(title)
 box.querySelector('p').textContent=body
 box.querySelector('[value=cancel]').textContent=trText('取消')
 box.querySelector('[value=confirm]').textContent=trText(action)
 document.body.append(box)
 return new Promise(resolve=>{
  box.onclose=()=>{box.remove();resolve(box.returnValue==='confirm')}
  box.showModal()
 })
}
function taskDialog(remove){
 const task=id
 const en=uiLang==='en'
 const title=remove?(en?'Delete task':'删除任务'):(en?'Rename task':'重命名任务')
 modal(title,'<form id="taskForm">'+(remove?'<p class="taskName">'+esc(t.title)+'</p><p>'+(en?'This deletes the local chat history. Project files stay intact.':'将删除本地聊天记录，项目文件会保留。')+'</p>':'<input id="taskName" maxlength="56" aria-label="'+title+'" required>')+'<div class="row"><button type="button" id="cancelTask">'+(en?'Cancel':'取消')+'</button><button type="submit" class="'+(remove?'danger':'primary')+'">'+(remove?(en?'Delete':'删除'):(en?'Save':'保存'))+'</button></div></form>')
 $('cancelTask').onclick=()=>dialog.close()
 if(remove)$('cancelTask').focus()
 else{$('taskName').value=t.title;$('taskName').select()}
 $('taskForm').onsubmit=async e=>{
  e.preventDefault()
  const value=remove?'':$('taskName').value.trim()
  if(!remove&&!value)return $('taskName').focus()
  if(id!==task||busy)return dialog.close()
  const btn=e.currentTarget.querySelector('[type=submit]')
  if(btn.disabled)return
  btn.disabled=true
  try{
   await api(remove?'delete':'rename',remove?{}:{value})
   dialog.close()
   if(remove)switchTo('');else sync()
  }finally{btn.disabled=false}
 }
}
$('rename').onclick=()=>taskDialog(false)
$('del').onclick=()=>taskDialog(true)
$('side').onclick=()=>{panelChoice=true;syncPanel()}
$('hide').onclick=()=>{panelChoice=document.body.classList.contains('empty')?null:false;syncPanel()}
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!document.querySelector('dialog[open]')&&narrow.matches)$('hide').click()})
$('export').onclick=()=>{let a=document.createElement('a');a.download=t.title.replace(/[^\w\u4e00-\u9fa5]/g,'_')+'.md';a.href=URL.createObjectURL(new Blob([t.messages.map(m=>'## '+m.who+'\n\n'+m.text).join('\n\n')],{type:'text/markdown'}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}
$('attach').onclick=()=>$('file').click()
$('file').onchange=async e=>{let f=e.target.files[0];if(!f)return;e.target.value='';if(f.size>80000)return note('文本材料过长，请先节选');let v=$('msg').value+'\n材料 '+f.name+'\n'+await f.text();if(v.length>20000)return note('输入上限 20000 字符');$('msg').value=v}

function modal(title,html){dialog.classList.remove('wfDialog','tbDialog');$('title').innerText=title;$('modal').innerHTML=html+'<div id="warning" style="color:#c45039"></div>';dialog.showModal();$('modal').scrollTop=0;translateChrome()}
 translateChrome()
$('close').onclick=()=>dialog.close()
$('skills').onclick=$('choose').onclick=async()=>{
 library=await api('skills')
 modal('技能库 · '+library.length,'<div class="row"><input class="grow" id="search" placeholder="搜索技能、说明或路径"><select id="source"><option value="">全部来源</option>'+[...new Set(library.map(x=>x.source))].map(o=>'<option>'+o+'</option>').join('')+'</select><button data-a="zip">导入 ZIP</button><button data-a="reacheck">REA 文件检查</button><button data-a="rescan">刷新</button></div><p class="muted">最多选 3 项。只读取说明，不自动运行脚本和插件。</p><div id="results"></div>')
 $('search').oninput=$('source').onchange=()=>{visibleRows=75;filter()};filter()
}
function filter(){
 let q=$('search').value.toLowerCase(),source=$('source').value
 let found=library.filter(k=>(!source||k.source===source)&&(k.name+k.path+k.desc).toLowerCase().includes(q));$('results').innerHTML=found.slice(0,visibleRows).map(k=>'<div class="option"><div class="row"><b><span class="chip">'+esc(k.source)+'</span>'+esc(k.name)+'</b><div style="display:flex;flex-shrink:0"><button data-a="viewskill" data-v="'+k.id+'">查看</button><button class="'+(chosen.includes(k.id)?'chip blue':'primary')+'" data-a="skill" data-v="'+k.id+'">'+(chosen.includes(k.id)?'移除':'选用')+'</button></div></div><p>'+esc(k.desc)+'</p><p>'+esc(k.path)+'</p></div>').join('')+(found.length>visibleRows?'<button class="block" data-a="more">继续显示 · 共 '+found.length+' 条</button>':'')||'无匹配结果'
}
async function vmPanel(command=''){
 const hosts=await api('hosts')
 modal('虚拟机与 SSH',(metrics.vms||[]).map(v=>'<div class="option"><div class="row"><b>'+esc(v.name)+'</b><div><span class="chip">'+v.state+'</span>'+(v.state==='路径失效'?'':(v.state==='运行中'?'<button data-a="ip" data-v="'+v.id+'">获取 IP</button>':'')+'<button data-a="vm" data-v="'+v.id+'-open">打开</button><button data-a="vm" data-v="'+v.id+'-'+(v.state==='运行中'?'suspend':'start')+'">'+(v.state==='运行中'?'挂起':'启动')+'</button>')+'</div></div><p>'+esc(v.path)+'</p></div>').join('')+'<h3>SSH 终端</h3><div class="row"><input class="grow" id="host" list="hosts" placeholder="SSH 别名或 user@IP"><datalist id="hosts">'+hosts.map(i=>'<option>'+esc(i)+'</option>').join('')+'</datalist><input id="port" style="width:85px" placeholder="端口"><button data-a="terminal">打开终端</button></div><p class="muted">首次连接请核对主机指纹。远程执行需免密登录，请先核对命令。输出不会自动发给模型。</p><textarea id="cmd" rows="3" placeholder="例如 uname -a"></textarea><div class="row"><button data-a="back">将输出插入草稿</button><button data-a="exec" class="primary">执行命令</button></div><pre id="console">尚未连接</pre>')
 $('host').value=localStorage.hostDesk||'';$('port').value=localStorage.portDesk||'';$('cmd').value=command
}
$('vms').onclick=()=>vmPanel()
$('help').onclick=()=>{
 const en=uiLang==='en'
 const items=en?[
  ['Tasks and models','Ctrl + K creates a task. Enter sends it. Shift + Enter starts a new line. Tasks run one at a time. Auto picks a model. In Team mode GPT plans and reviews, and DS carries out the work. Model settings are saved per task.'],
  ['Goals and usage','Goals can run for multiple rounds, retry after interruptions and resume on restart. Each round uses quota. Stopping leaves existing changes in place. GPT limits and the local DS balance may lag behind the provider.'],
  ['Projects and permissions','Full access is the default. Project edits are reviewed by GPT. One-time access resets after use. Backups and chats are stored in %LOCALAPPDATA%\\DualDeskData. Alternative projects only copy searchable files. Check the data and environment separately.'],
  ['Tools and skills','Local tools can read and change files and run commands as your Windows user without further confirmation. Agents can use them automatically. Tool results may be sent to the model. REA inspects files locally.'],
  ['Privacy','The selected models receive your request, recent excerpts, skill instructions and relevant file content. DS and Team skip earlier GPT-only turns. Remove confidential information before sending.']
 ]:[
  ['新建和发送','Ctrl + K 新建任务，Enter 发送，Shift + Enter 换行。任务按顺序运行。自动模式根据内容选择模型，协作模式由 GPT 规划和复核，DS 执行。在「模型设置」里可为当前任务调整思考深度。'],
  ['持续目标和额度','持续目标会多轮执行，遇到临时错误会重试，重启后也会继续。每轮都会消耗额度。停止任务会保留已完成的修改。GPT 额度约每 90 秒更新，DS 余额来自本地记录，实际用量以服务商为准。'],
  ['项目和权限','项目默认完全访问。输入项目名可自动查找文件，修改经 GPT 审查后写入。单次检索或写入后恢复手动权限。项目检索支持 UTF-8 文本和代码，每次最多 12 个目标。备选项目只复制可检索文件，数据和环境需另行核对。'],
  ['工具和技能','工具可用当前 Windows 账户读写本机文件、运行命令，无需逐次确认。智能体可自动调用工具和匹配技能，调用记录见对话。REA 在本机检查文件，部分反编译功能需要 Ghidra 或 IDA。'],
  ['隐私和存储','请求、近期对话摘录、技能说明及相关文件内容可能发送给所选模型。DS 和协作模式会跳过之前仅用 GPT 的问答。发送前请移除敏感信息。聊天和备份保存在 %LOCALAPPDATA%\\DualDeskData。']
 ]
 modal(en?'Help':'帮助','<div class="helpList">'+items.map(([title,body],i)=>'<details '+(i===0?'open':'')+'><summary>'+esc(title)+'</summary><p>'+esc(body)+'</p></details>').join('')+'</div>')
}
$('language').onclick=openLanguage
$('apiModels').onclick=openApiModels
document.addEventListener('click',async e=>{
 const el=e.target.closest('button');if(!el)return
 let {a,v,m}=el.dataset
 if(a==='gptAutoResume'){await api('gptAutoResume',{value:v==='1'});await sync();return}
 if(a==='dropWorkflow'){pendingWorkflow=null;return sync()}
 if(a&&a.startsWith('wf'))return wfAction(a,v,el)
 if(a&&a.startsWith('tb'))return tbAction(a,v,el)
  if(m){if(busy&&!liveSwitch)return note('重启应用后可在运行中切换模型');await api('mode',{value:m});await sync();return}
  if(a==='reacheck'){
   el.disabled=true
   try{
    const report=await api('reacheck')
    if(!report)return
    lastRea=report
    modal('REA 文件检查 · '+report.name,'<p class="muted">静态检查无法判断程序运行时的行为。</p>'+(report.ok?'':'<p class="bad">文件检查未完成。</p>')+'<div class="row"><button class="primary" data-a="useRea">插入草稿</button></div><pre style="white-space:pre-wrap;max-height:55vh;overflow:auto;background:#f2f8fa;padding:12px;font-size:12px">'+esc(report.text)+'</pre>')
   }finally{el.disabled=false}
   return
  }
  if(a==='useRea'){
   if(!lastRea)return
   const body=lastRea.text
   const addition='\nREA 文件检查报告（'+lastRea.name+'）\n'+body+'\n'
   if($('msg').value.length+addition.length>20000)return note('输入框空间不足，请先清理草稿或只复制需要的字段')
   $('msg').value+=addition
   dialog.close()
   $('msg').focus()
   return
  }
  if(a==='switch'&&v!==id)return switchTo(v)
 if(a==='pick')return $('pick').click()
 if(a==='refresh'){el.disabled=true;setTimeout(()=>el.disabled=false,6000);note('正在刷新额度和系统状态');await api('refresh')}
 if(a==='copy'){await navigator.clipboard.writeText(t.messages[v].text);return note('已复制')}
 if(a==='reuse'){editor.value=t.messages.findLast(m=>m.who==='我')?.text||'';focusEditor()}
 if(a==='toSSH')return vmPanel(t.messages[v].text)
 if(a==='stop'||a==='detach'||a==='folder'){if(a==='stop')focusEditor();await api(a);if(a==='detach'){projectScope='none';authorizedRoot=''}}
 if(a==='package')await api('package',{package:v})
 if(a==='continueGoal'){await api(a);return sync()}
 if(a==='previewPlan'){el.disabled=true;try{await api('previewPlan');await sync()}finally{el.disabled=false};return}
 if(a==='resumePatch'){el.disabled=true;try{await api('resumePatch');await sync()}finally{el.disabled=false};return}
 if(a==='openBranch'||a==='openProgress'){await api('openBranch',{index:Number(el.dataset.v),progress:a==='openProgress'});return}
 if(a==='resumeReview')await api('resumeReview')
 if(a==='undo'&&await confirmAction('撤回修改',uiLang==='en'?'Restore the backup and remove unmodified files created in this step.':'将恢复上一步备份，并移除该步新建且未变动的文件。','撤回',true))await api('undo')
 if(a==='skill'||a==='drop'){
 let value=chosen.includes(v)?chosen.filter(s=>s!==v):[...chosen,v];if(value.length>3)return note('最多选择 3 个技能')
 await api('select',{value});chosen=value;if(dialog.open)filter()
 }
 if(a==='more'){visibleRows+=100;filter();return}
 if(a==='viewskill'){
  let txt=await api('viewskill',{value:v}),box=el.closest('.option'),old=box.querySelector('pre')
  if(old){old.remove();return}
  let pre=document.createElement('pre');pre.style.cssText='white-space:pre-wrap;background:#f2f8fa;padding:12px;font-size:12px';pre.innerText=txt;box.appendChild(pre);return
 }
 if(a==='zip'){
  el.disabled=true;try{let n=await api('import');if(n!=null){dialog.close();await $('skills').onclick();note('已新增 '+n+' 份技能说明。')}}finally{el.disabled=false}
  return
 }
 if(a==='rescan'){library=await api('skills',{refresh:true});filter();$('title').innerText='技能库 · '+library.length}
 if(a==='ip'){let addr=await api('vm',{vm:v,kind:'ip'});let u=$('host').value.split('@');$('host').value=(u.length===2?u[0]+'@':'')+addr;note('已填入地址，请核对 SSH 用户名。');return}
 if(a==='vm'){let [vm,kind]=v.split('-');if(!await confirmAction(el.innerText+trText('虚拟机'),metrics.vms.find(x=>x.id===vm).name,el.innerText,kind==='suspend'))return
 el.disabled=true;try{await api('vm',{vm,kind});await sync();dialog.close();await vmPanel()}finally{el.disabled=false}}
 if(a==='exec'||a==='terminal'){
 let host=$('host').value.trim(),port=$('port').value.trim(),command=$('cmd').value
 if(!host)return note('请输入 SSH 主机')
 if(a==='exec'&&!await confirmAction('执行远程命令',host+(port?' · '+port:'')+'\n\n'+command,'执行命令',true))return
 localStorage.hostDesk=host;localStorage.portDesk=port;el.disabled=true;$('console').innerText='正在连接…'
 try{$('console').innerText=await api('ssh',{host,port,command,terminal:a==='terminal'})}finally{el.disabled=false}
 }
 if(a==='back'){$('msg').value+='\n'+$('console').innerText;dialog.close();$('msg').focus()}
 if(a)sync()
})
poll()
$('pickImage').onclick=async()=>{await api('picture');await sync()}
$('modelPicker').onclick=async()=>{
 if(busy&&!liveSwitch)return note('重启应用后可在运行中切换模型')
 const task=id, liveChoice=busy||!!t.goalRun, selection={mode:!liveChoice&&projectScope!=='none'?'team':mode,gpt:t.gptModel||'',gptEffort:t.gptEffort||'auto',ds:t.dsModel||'deepseek-flash',dsEffort:t.dsEffort||'auto',local:t.localModel||'',extModel:t.extModel||''}
 modal('模型设置','<p>正在加载模型…</p>')
 const fields=()=>{for(const name of ['mode','gpt','gptEffort','ds','dsEffort','local','extModel']){const el=$('pick-'+name);if(el)selection[name]=el.value}}
 function draw(catalog){
  if(!dialog.open||id!==task)return
  const field=(name,label,values)=>'<label class="modelField"><span>'+label+'</span><select id="pick-'+name+'">'+Object.entries(values).map(([value,nameText])=>'<option value="'+esc(value)+'">'+esc(nameText)+'</option>').join('')+'</select></label>'
  const modes={auto:'自动',gpt:'仅 GPT',ds:'仅 DeepSeek',team:'GPT 与 DS 分工',external:'外部 API 模型'}
  if(!liveChoice&&catalog.allowed&&Object.keys(catalog.local).length)modes.local='仅本机模型'
  const gpts={'':'使用 Codex 默认模型',...catalog.gpt}
  if(selection.gpt&&!gpts[selection.gpt])gpts[selection.gpt]=selection.gpt+'（上次选择）'
  const effortOrder=['low','medium','high','xhigh','max','ultra','persistent']
  const gptEffortOptions=(model)=>{
   let supported=(catalog.gptEfforts&&catalog.gptEfforts[model||''])||null
   if(!supported){const all=[];for(const list of Object.values(catalog.gptEfforts||{}))for(const x of list)if(!all.includes(x))all.push(x);supported=all.length?all:effortOrder}
   supported=effortOrder.filter(x=>supported.includes(x))
   const out={auto:'自动判断'}
   for(const x of supported)out[x]=GPT_EFFORT_NAMES[x]||x
   return out
  }
  const dsEffortOptions=()=>{const out={auto:'自动判断'};for(const x of (catalog.dsEfforts||['off','low','high','max']))out[x]=DS_EFFORT_NAMES[x]||x;return out}
  const extOpts={'':'未选择外部模型'};for(const x of (catalog.external||[]))extOpts[x.id]=x.label;if(selection.extModel&&!extOpts[selection.extModel])extOpts[selection.extModel]=selection.extModel+'（已保存）'
  $('modal').innerHTML=field('mode',liveChoice?'后续调用':'运行模式',modes)+field('gpt','GPT 模型',gpts)+field('gptEffort','GPT 思考深度',gptEffortOptions(selection.gpt))+field('ds','DS 模型',catalog.ds)+field('dsEffort','DS 思考深度',dsEffortOptions())+field('extModel','外部模型',extOpts)+
   (modes.local?field('local','本机模型',catalog.local):'')+'<div class="modelAccess"><div class="row"><b>本机模型权限</b><span class="chip">'+(catalog.allowed?'已授权':'待授权')+'</span></div><p class="muted">'+(catalog.allowed?'发现 '+Object.keys(catalog.local).length+' 个本机模型，可按端口添加兼容 OpenAI 的服务。':'授权后可查找和调用本机模型。')+'</p><div class="row"><button id="grantAccess">'+(catalog.allowed?'撤销本机模型授权':'允许调用本机模型')+'</button>'+(catalog.allowed?'<div><input id="modelPort" placeholder="可选端口" inputmode="numeric"><button id="scanModels">重新扫描</button></div>':'')+'</div></div><div class="row"><small class="muted">'+(liveChoice?'当前请求继续执行，下次调用生效':'仅用于当前任务，下次发送时生效')+'</small><button class="primary" id="saveModels">保存</button></div><div id="warning">'+esc(catalog.error)+'</div>'
  for(const k of ['mode','gpt','gptEffort','ds','dsEffort','local','extModel']){
   const el=$('pick-'+k)
   if(el&&Array.from(el.options).some(o=>o.value===selection[k]))el.value=selection[k]
  }
  if($('pick-gptEffort')&&$('pick-gptEffort').selectedIndex<0)$('pick-gptEffort').value='auto'
  const update=()=>{
   const route=$('pick-mode').value
   const noGpt=route==='ds'||route==='local'||route==='external',noDs=route==='gpt'||route==='local'||route==='external'
   $('pick-gpt').disabled=noGpt;$('pick-gptEffort').disabled=noGpt
   $('pick-ds').disabled=noDs;$('pick-dsEffort').disabled=noDs
   if($('pick-local'))$('pick-local').disabled=route!=='local'
   for(const key of ['gpt','gptEffort','ds','dsEffort','local']){
    const field=$('pick-'+key)
    if(field)field.closest('label').hidden=field.disabled
   }
   $('pick-extModel').closest('label').hidden=route!=='external'
  }
  $('pick-gpt').onchange=()=>{
   fields()
   const opts=gptEffortOptions(selection.gpt),el=$('pick-gptEffort'),current=selection.gptEffort
   el.innerHTML=Object.entries(opts).map(([value,nameText])=>'<option value="'+esc(value)+'">'+esc(nameText)+'</option>').join('')
   el.value=opts[current]?current:'auto';selection.gptEffort=el.value
  }
  $('pick-mode').disabled=!liveChoice&&projectScope!=='none'
  $('pick-mode').onchange=update;update();translateChrome()
  $('grantAccess').onclick=async e=>{
   fields()
   if(!catalog.allowed&&!await confirmAction('本机模型权限',uiLang==='en'?'Allow selkimi to discover and run local models? Project permissions stay unchanged.':'允许 selkimi 查找并调用本机模型？项目文件权限保持不变。','允许'))return
   e.target.disabled=true
   try{draw(await api('modelAccess',{allowed:!catalog.allowed}))}finally{e.target.disabled=false}
  }
  if($('scanModels'))$('scanModels').onclick=async e=>{
   fields();e.target.disabled=true
   try{draw(await api('modelAccess',{allowed:true,port:$('modelPort').value.trim()}))}finally{e.target.disabled=false}
  }
  $('saveModels').onclick=async e=>{
   fields();e.target.disabled=true
   try{await api('modelChoice',{...selection,id:task});dialog.close();await sync()}finally{e.target.disabled=false}
  }
 }
 try{draw(await api('models'))}catch(e){note(e.message)}
}
$('pick').onclick=async()=>{
 const task=id
 let folder=t.project||'',scope=projectScope==='none'?(t.access==='manual'?'none':'full'):projectScope
 const recent=await api('recentProjects')
 modal('项目与权限','<div class="projectSheet"><div class="row"><strong>项目目录</strong><button id="browseRoot" class="block">'+ico('folder')+'选择文件夹</button></div><div id="chosenRoot"></div><div id="recentRoots"></div><fieldset id="scopeOptions"><legend>访问范围</legend></fieldset><p class="muted">DS 会收到路径和代码摘录，GPT 会收到需求、引用或完整补丁及检查结果。</p><div class="row"><small class="muted">单次检索或写入后，恢复手动权限。</small><button id="confirmRoot" class="primary">保存权限</button></div></div>')
 const choices=[['full','完全访问 · 持续生效','自动或协作模式可按项目名读取文件。修改经 GPT 审查后写入。'],['none','仅对话','保留目录，本轮只使用对话材料。'],['read','仅检索','DS 查找文件并标注行号，GPT 复核结论。'],['write','审查通过后写入','DS 提交修改，GPT 审查通过后写入并备份。']]
 function update(){
  $('chosenRoot').innerText=folder||trText('尚未选择文件夹')
  $('confirmRoot').disabled=!['none','full'].includes(scope)&&!folder
  $('recentRoots').innerHTML=recent.length?'<small>最近项目</small> '+recent.map((path,i)=>'<button data-root-index="'+i+'" title="'+esc(path)+'">'+esc(path.split(/[\\/]/).pop())+'</button>').join(''):''
  $('scopeOptions').innerHTML='<legend>访问范围</legend>'+choices.map(([value,label,info])=>'<label class="scopeCard"><input type="radio" name="projectAccess" value="'+value+'" '+(scope===value?'checked':'')+'><span><b>'+label+'</b><small>'+info+'</small></span></label>').join('')
 }
 $('scopeOptions').onchange=e=>{scope=e.target.value;update();translateChrome()}
 $('recentRoots').onclick=e=>{const btn=e.target.closest('[data-root-index]');if(btn){folder=recent[Number(btn.dataset.rootIndex)];update()}}
 $('browseRoot').onclick=async e=>{
  const btn=e.currentTarget;btn.disabled=true
  try{const result=await api('browseProject',{id:task});if(result&&dialog.open){folder=result;update()}}finally{btn.disabled=false}
 }
 $('confirmRoot').onclick=async()=>{await api('setProject',{id:task,path:folder,access:scope});authorizedRoot=folder;projectScope=scope==='full'?'none':scope;dialog.close();await sync();$('msg').focus()}
 update();translateChrome()
}

// ---- Tiered sub-agent workflows (REA: Langflow nodes/edges + ClawsGO chat-first agent UX) ----
const WF_KIND_LABEL={agent:'子智能体',gate:'复核闸门',parallel:'并行审查',end:'结束'}
const WF_GPT_EFFORTS=['auto','low','medium','high','xhigh','max','ultra','persistent']
const WF_DS_EFFORTS=['auto','off','low','high','max']
function wfClone(x){return JSON.parse(JSON.stringify(x))}
function wfFresh(){return {id:'',name:'新工作流',description:'',tier:'advanced',start:'n1',max_rounds:3,max_steps:18,nodes:[
 {id:'n1',type:'agent',title:'① 规划',role:'GPT',effort:'high',prompt:'根据用户任务制定简洁的执行计划与验收标准；只做规划，不执行。',x:20,y:50},
 {id:'n2',type:'agent',title:'② 执行',role:'DS',effort:'auto',prompt:'按照上游计划完成用户任务，交付可核对的成果；材料不足时说明缺口，不编造事实。',x:260,y:50}],
 edges:[{from:'n1',to:'n2',when:'always'}]}}
function wfNextId(prefix){let i=1;while(wfDraft.nodes.some(n=>n.id===prefix+i))i++;return prefix+i}
function wfNodeName(wid){let n=(wfDraft?.nodes||[]).find(n=>n.id===wid);return n?(n.title||n.id):wid}
function wfEffortOptions(role,value){const list=role==='GPT'?WF_GPT_EFFORTS:WF_DS_EFFORTS;const v=list.includes(value)?value:'auto';return list.map(x=>'<option value="'+x+'"'+(x===v?' selected':'')+'>'+esc(EFFORT_LABEL[x]||x)+'</option>').join('')}
function wfEdgeMarkup(){
 let html='<defs><marker id="wfArrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z"/></marker></defs>'
 for(const e of (wfDraft?.edges||[])){
  const a=wfDraft.nodes.find(n=>n.id===e.from),b=wfDraft.nodes.find(n=>n.id===e.to);if(!a||!b)continue
  const ax=Number(a.x||0),ay=Number(a.y||0),bx=Number(b.x||0),by=Number(b.y||0)
  let p='',mx=0,my=0
  if(bx+176<=ax+4){ // target is to the left (review loop / pass edge): enter it from the right
   const x1=ax,y1=ay+31,x2=bx+176,y2=by+31,dx=Math.max(24,(x1-x2)/2)
   p='M '+x1+' '+y1+' C '+(x1-dx)+' '+y1+' '+(x2+dx)+' '+y2+' '+x2+' '+y2;mx=(x1+x2)/2;my=(y1+y2)/2-6
  }else if(Math.abs(bx-ax)<30&&Math.abs(by-ay)>70){ // vertical movement: exit bottom, enter top
   const x1=ax+88,y1=ay+62,x2=bx+88,y2=by,dy=Math.max(24,Math.abs(y2-y1)/2)
   p='M '+x1+' '+y1+' C '+x1+' '+(y1+dy)+' '+x2+' '+(y2-dy)+' '+x2+' '+y2;mx=x1+8;my=(y1+y2)/2
  }else{ // normal left-to-right edge
   const x1=ax+176,y1=ay+31,x2=bx,y2=by+31,dx=Math.max(24,Math.abs(x2-x1)/2)
   p='M '+x1+' '+y1+' C '+(x1+dx)+' '+y1+' '+(x2-dx)+' '+y2+' '+x2+' '+y2;mx=(x1+x2)/2;my=(y1+y2)/2-6
  }
  const cls=e.when==='pass'?'pass':e.when==='fail'?'fail':'always'
  html+='<path class="wfEdge '+cls+'" d="'+p+'" marker-end="url(#wfArrow)"/>'
  if(e.when&&e.when!=='always')html+='<text class="wfEdgeText '+cls+'" x="'+mx+'" y="'+my+'">'+(e.when==='pass'?'PASS':'需修改')+'</text>'
 }
 return html
}
function drawWfEdges(){const svg=$('wfEdges');if(svg)svg.innerHTML=wfEdgeMarkup()}
function wfInspectorHTML(){
 const n=(wfDraft.nodes||[]).find(x=>x.id===wfSel)
 if(!n)return '<div class="wfInspector"><p class="muted">选择节点后可编辑。</p></div>'
 let h='<div class="wfInspector"><div class="row"><b>节点配置</b><span class="chip">'+esc(WF_KIND_LABEL[n.type]||n.type)+'</span></div>'
 h+='<label>标题<input data-wf-field="title" value="'+esc(n.title||n.id)+'"></label>'
 if(n.type==='agent'){
  h+='<label>模型<select data-wf-field="role"><option value="GPT"'+(n.role==='GPT'?' selected':'')+'>GPT</option><option value="DS"'+(n.role==='DS'?' selected':'')+'>DeepSeek</option></select></label>'
  h+='<label>思考深度<select data-wf-field="effort">'+wfEffortOptions(n.role||'DS',n.effort||'auto')+'</select></label>'
  const troles=[['','通用'],['team-lead','team-lead · 计划/拆分/总复核'],['implementer','implementer · 独立子任务实现'],['reviewer','reviewer · 只读审查'],['debugger','debugger · 只读诊断']]
  h+='<label>团队角色<select data-wf-field="teamRole">'+troles.map(([v,t])=>'<option value="'+v+'"'+((n.teamRole||'')===v?' selected':'')+'>'+t+'</option>').join('')+'</select></label>'
  const owns=Array.isArray(n.owns)?n.owns.join(', '):(n.owns||'')
  h+='<label>文件所有权（只可修改这些路径）<input data-wf-field="owns" value="'+esc(owns)+'" placeholder="如 src/a.py, tests/**"></label>'
  h+='<small class="muted">只有 implementer 可在 owns 范围写入；其他团队角色只读。{{input}} 任务　{{previous}} 上一步输出　{{round}} 轮次</small>'
 }else if(n.type==='gate'){
  h+='<p class="muted">根据上一步末行的 <b>[PASS]</b> 或 <b>[REVISE]</b> 选择下一步。</p>'
 }else if(n.type==='parallel'){
  h+='<p class="muted">并行审查：这些 reviewer 分支同时运行，全部通过才继续。<br>分支：'+esc((n.branches||[]).map(x=>wfNodeName(x)).join('、')||'（无）')+'<br>汇合节点：'+esc(wfNodeName(n.join||'')||'（无）')+'</p>'
 }else{
  h+='<p class="muted">流程到此结束。没有后续连线的节点也会结束流程。</p>'
 }
 h+='<div class="row"><button data-a="wfStart" '+(wfDraft.start===n.id?'disabled':'')+'>设为起点</button><button data-a="wfDelNode" '+(wfDraft.nodes.length<=1?'disabled':'')+'>删除节点</button></div>'
 const others=wfDraft.nodes.filter(x=>x.id!==n.id)
 if(others.length){
  h+='<div class="wfConnect"><label>从「'+esc(n.title||n.id)+'」连接到<select id="wfEdgeTo">'+others.map(x=>'<option value="'+esc(x.id)+'">'+esc(x.title||x.id)+'</option>').join('')+'</select></label>'
  h+='<label>条件<select id="wfEdgeWhen"><option value="always">总是</option><option value="pass">PASS · 通过</option><option value="fail">REVISE · 需修改</option></select></label><button class="block" data-a="wfAddEdge">＋ 添加连线</button></div>'
 }
 h+='</div>'
 return h
}
function paintWorkflow(){
 if(!wfDraft)return
 const sel=wfDraft.nodes.find(n=>n.id===wfSel)
 const list=wfList.map(w=>'<button class="wfItem '+(w.id===wfDraft.id?'sel ':'')+(w.tier==='simple'?'simple':'advanced')+'" data-a="wfPick" data-v="'+esc(w.id)+'"><b>'+esc(w.name||'未命名')+'</b><small>'+esc(w.tier==='simple'?'文字描述':'流程图')+' · '+(w.nodes||[]).length+' 个节点</small></button>').join('')
 let main=''
 if(wfTab==='natural'){
  main='<div class="wfNaturalPane"><label class="muted">分工和复核规则</label>'+
   '<textarea id="wfNatural" rows="7" placeholder="例如，DS 整理材料，GPT 复核。需要修改时退回 DS，最多三轮。">'+esc(wfNatural||'')+'</textarea>'+
   '<div class="row"><button class="primary" data-a="wfCompose" '+(wfBusy?'disabled':'')+'>'+(wfBusy?'正在生成…':'用 GPT 生成流程图')+'</button><span class="muted">生成后可编辑节点。</span></div>'+
   '</div>'
 }else{
  const nodes=wfDraft.nodes.map(n=>'<div class="wfNode '+n.type+(n.id===wfSel?' sel':'')+'" data-wf-node="'+esc(n.id)+'" title="拖动改位置，点击选中" style="left:'+Number(n.x||0)+'px;top:'+Number(n.y||0)+'px"><span class="wfKind">'+esc(WF_KIND_LABEL[n.type]||n.type)+'</span><b>'+esc(n.title||n.id)+'</b><small>'+esc(n.type==='agent'?((n.teamRole?n.teamRole+' · ':'')+(n.role||'DS')+' · '+settingLabel(n.effort)):(n.type==='gate'?'PASS / REVISE':n.type==='parallel'?'并行运行 reviewer':'流程终点'))+'</small></div>').join('')
  const edgeList=wfDraft.edges.length?wfDraft.edges.map((e,i)=>'<span class="wfEdgeChip">'+esc(wfNodeName(e.from))+' → '+esc(wfNodeName(e.to))+'<select data-wf-edge="'+i+'" title="连线条件"><option value="always"'+(e.when==='always'?' selected':'')+'>总是</option><option value="pass"'+(e.when==='pass'?' selected':'')+'>PASS</option><option value="fail"'+(e.when==='fail'?' selected':'')+'>需修改</option></select><button data-a="wfDelEdge" data-v="'+i+'" title="删除连线">×</button></span>').join(''):'<span class="muted">暂无连线</span>'
  main='<div class="wfMetaRow"><label>名称<input id="wfName" data-wf-meta="name" value="'+esc(wfDraft.name||'')+'"></label><label class="grow">说明<input data-wf-meta="description" value="'+esc(wfDraft.description||'')+'"></label></div>'+
   '<div class="wfEdit"><div class="wfCanvasWrap"><div class="wfCanvas" id="wfCanvas" style="width:760px;height:370px"><svg id="wfEdges" width="760" height="370" aria-hidden="true">'+wfEdgeMarkup()+'</svg>'+nodes+'</div><small class="muted">拖动节点可调整位置</small></div>'+wfInspectorHTML()+'</div>'+
   '<div class="wfSettingsRow"><label>最大复核轮次<input type="number" min="1" max="8" data-wf-meta="max_rounds" value="'+esc(wfDraft.max_rounds||3)+'"></label><label>最多执行节点数<input type="number" min="1" max="40" data-wf-meta="max_steps" value="'+esc(wfDraft.max_steps||16)+'"></label><span class="wfEdgeList">'+edgeList+'</span></div>'+
   '<div class="row wfActions"><button data-a="wfAddAgent">＋ 子智能体</button><button data-a="wfAddGate">＋ 闸门</button><button data-a="wfAddEnd">＋ 结束</button><span class="grow"></span><button class="primary" data-a="wfSave" '+(wfBusy?'disabled':'')+'>保存</button></div>'
 }
 $('modal').innerHTML='<div class="wfWrap"><div class="wfSide"><div class="row"><b>我的工作流</b><button data-a="wfNew">＋ 新建</button></div><div class="wfList">'+(list||'<span class="muted">暂无工作流</span>')+'</div></div><div class="wfMain"><div class="wfHead"><div class="wfTabbar"><button data-a="wfTab" data-v="natural" class="'+(wfTab==='natural'?'selected':'')+'">文字描述</button><button data-a="wfTab" data-v="advanced" class="'+(wfTab==='advanced'?'selected':'')+'">流程图</button></div><span class="grow"></span>'+(wfDraft.id?'<button data-a="wfDelete" title="删除此工作流">删除</button>':'')+'<button class="primary" data-a="wfUse" '+(wfBusy?'disabled':'')+'>保存并选用</button></div><div class="wfNotice" role="status">'+esc(wfNotice||'')+'</div>'+main+'<div id="warning" style="color:#c45039"></div></div></div>'
 wireWfCanvas();translateChrome()
}
function wireWfCanvas(){
 const canvas=$('wfCanvas');if(!canvas)return
 canvas.querySelectorAll('.wfNode').forEach(el=>{
  const node=wfDraft.nodes.find(n=>n.id===el.dataset.wfNode);if(!node)return
  let drag=null,dragged=false
  el.addEventListener('pointerdown',e=>{
   if(e.button!==0)return
   drag={x:e.clientX,y:e.clientY,ox:Number(node.x||0),oy:Number(node.y||0)};dragged=false
   try{el.setPointerCapture(e.pointerId)}catch(_){}
  })
  el.addEventListener('pointermove',e=>{
   if(!drag)return
   const dx=e.clientX-drag.x,dy=e.clientY-drag.y
   if(Math.abs(dx)+Math.abs(dy)>2)dragged=true
   if(!dragged)return
   node.x=Math.max(0,Math.min(570,Math.round(drag.ox+dx)));node.y=Math.max(0,Math.min(330,Math.round(drag.oy+dy)))
   el.style.left=node.x+'px';el.style.top=node.y+'px';drawWfEdges()
  })
  const endDrag=e=>{
   if(!drag)return
   drag=null;try{el.releasePointerCapture(e.pointerId)}catch(_){}
   wfSel=node.id;paintWorkflow()
  }
  el.addEventListener('pointerup',endDrag);el.addEventListener('pointercancel',()=>{drag=null})
 })
}
async function wfSaveCurrent(){
 if(wfBusy||!wfDraft)return false
 wfBusy=true;wfNotice='正在保存…';paintWorkflow()
 try{
  let saved=await api('workflowSave',{workflow:wfDraft})
  wfDraft=wfClone(saved);wfList=await api('workflows');wfSel=(wfDraft.nodes||[]).some(n=>n.id===wfSel)?wfSel:wfDraft.start
  wfBusy=false;wfNotice='已保存：'+wfDraft.name;paintWorkflow();return true
 }catch(e){wfBusy=false;wfNotice='保存失败：'+(e.message||e);paintWorkflow();return false}
}
async function wfAction(a,v,el){
 if(wfBusy&&['wfCompose','wfSave','wfUse','wfDelete'].includes(a))return
 if(a==='wfNew'){wfDraft=wfFresh();wfSel=null;wfTab='advanced';wfNatural='';wfNotice='未保存';paintWorkflow();return}
 if(a==='wfPick'){const w=wfList.find(x=>x.id===v);if(!w)return;wfDraft=wfClone(w);wfSel=wfDraft.start||(wfDraft.nodes[0]||{}).id||null;wfTab=w.tier==='simple'?'natural':'advanced';wfNatural=w.description||'';wfNotice='';paintWorkflow();return}
 if(a==='wfTab'){wfTab=v==='natural'?'natural':'advanced';if(wfTab==='advanced'&&!wfSel)wfSel=wfDraft.start||(wfDraft.nodes[0]||{}).id;wfNotice='';paintWorkflow();return}
 if(a==='wfCompose'){
  const text=($('wfNatural')?.value||'').trim();if(!text)return note('请填写分工和复核规则')
  wfNatural=text;wfBusy=true;wfNotice='正在生成流程图…';paintWorkflow()
  try{
   const r=await api('workflowCompose',{text});wfDraft=wfClone(r.workflow);wfSel=wfDraft.start;wfTab='advanced';wfBusy=false
   wfNotice=(r.warning?'⚠ '+r.warning+'。':'')+'草稿已生成，请检查节点。';paintWorkflow()
  }catch(e){wfBusy=false;wfNotice='生成失败：'+(e.message||e);paintWorkflow()}
  return
 }
 if(a==='wfSave'){await wfSaveCurrent();return}
 if(a==='wfUse'){
  if(!(await wfSaveCurrent()))return
  pendingWorkflow={id:wfDraft.id,name:wfDraft.name};wfNotice=''
  dialog.classList.remove('wfDialog');dialog.close();await sync();note('已选择工作流：'+wfDraft.name);$('msg').focus();return
 }
 if(a==='wfDelete'){
  if(!wfDraft.id||!await confirmAction('删除工作流',wfDraft.name+'\n'+(uiLang==='en'?'Existing chats will be kept.':'已有的对话记录会保留。'),'删除',true))return
  try{await api('workflowDelete',{workflowId:wfDraft.id});wfList=await api('workflows');wfDraft=wfList.length?wfClone(wfList[0]):wfFresh();wfSel=wfDraft.start||null;wfTab=wfDraft.tier==='simple'?'natural':'advanced';wfNatural=wfDraft.description||'';wfNotice='已删除';paintWorkflow()}catch(e){wfNotice='删除失败：'+(e.message||e);paintWorkflow()}
  return
 }
 if(a==='wfAddAgent'){const id=wfNextId('n');wfDraft.nodes.push({id,type:'agent',teamRole:'implementer',owns:'',title:'子智能体 '+id,role:'DS',effort:'auto',prompt:'你是子智能体。根据上游输入和用户任务完成分配给你的工作；不确定时说明缺口，不编造事实。',x:20+((wfDraft.nodes.length%3)*230),y:40+(Math.floor(wfDraft.nodes.length/3)*140)});wfSel=id;wfNotice='';paintWorkflow();return}
 if(a==='wfAddGate'){const id=wfNextId('g');wfDraft.nodes.push({id,type:'gate',title:'复核闸门',x:20+((wfDraft.nodes.length%3)*230),y:40+(Math.floor(wfDraft.nodes.length/3)*140)});wfSel=id;wfNotice='';paintWorkflow();return}
 if(a==='wfAddEnd'){const id=wfNextId('e');wfDraft.nodes.push({id,type:'end',title:'完成',x:20+((wfDraft.nodes.length%3)*230),y:40+(Math.floor(wfDraft.nodes.length/3)*140)});wfSel=id;wfNotice='';paintWorkflow();return}
 if(a==='wfDelNode'){
  if((wfDraft.nodes||[]).length<=1)return
  wfDraft.nodes=wfDraft.nodes.filter(n=>n.id!==wfSel);wfDraft.edges=wfDraft.edges.filter(e=>e.from!==wfSel&&e.to!==wfSel)
  if(wfDraft.start===wfSel)wfDraft.start=(wfDraft.nodes[0]||{}).id||''
  wfSel=wfDraft.start||(wfDraft.nodes[0]||{}).id||null;paintWorkflow();return
 }
 if(a==='wfStart'){if(wfSel){wfDraft.start=wfSel;wfNotice='起点已改为：'+wfNodeName(wfSel);paintWorkflow()}return}
 if(a==='wfAddEdge'){
  const to=$('wfEdgeTo')?.value,when=$('wfEdgeWhen')?.value||'always'
  if(!wfSel||!to)return
  if(wfDraft.edges.some(e=>e.from===wfSel&&e.to===to&&e.when===when))return note('这条连线已经存在')
  wfDraft.edges.push({from:wfSel,to,when});wfNotice='已添加连线：'+wfNodeName(wfSel)+' → '+wfNodeName(to);paintWorkflow();return
 }
 if(a==='wfDelEdge'){wfDraft.edges.splice(Number(v),1);paintWorkflow();return}
}
document.addEventListener('input',e=>{
 const el=e.target
 if(el.id==='wfNatural'){wfNatural=el.value;return}
 if(!wfDraft)return
 if(el.dataset.wfMeta){wfDraft[el.dataset.wfMeta]=el.value;return}
 if(el.dataset.wfField){const node=wfDraft.nodes.find(n=>n.id===wfSel);if(node)node[el.dataset.wfField]=el.value}
})
document.addEventListener('change',e=>{
 const el=e.target
 if(!wfDraft)return
 if(el.dataset.wfEdge!==undefined&&el.dataset.wfEdge!==''){
  const edge=wfDraft.edges[Number(el.dataset.wfEdge)];if(edge)edge.when=el.value
 }
 if(el.dataset.wfField==='role'){
  const node=wfDraft.nodes.find(n=>n.id===wfSel)
  if(node){node.role=el.value;const allowed=node.role==='GPT'?WF_GPT_EFFORTS:WF_DS_EFFORTS;if(!allowed.includes(node.effort))node.effort='auto';paintWorkflow()}
 }
})
async function openWorkflows(){
 wfNotice='';wfBusy=false
 try{wfList=await api('workflows')}catch(e){return note(e.message||String(e))}
 if(!wfDraft||(wfDraft.id&&!wfList.some(w=>w.id===wfDraft.id)))wfDraft=wfList.length?wfClone(wfList[0]):wfFresh()
 wfTab=wfDraft.tier==='simple'?'natural':'advanced';wfSel=wfDraft.start||(wfDraft.nodes[0]||{}).id||null;wfNatural=wfDraft.tier==='simple'?(wfDraft.description||''):''
 modal('工作流','');dialog.classList.add('wfDialog');paintWorkflow()
}
$('workflows').onclick=openWorkflows
api('workflows').then(v=>{wfList=v;let c=$('workflowCount');if(c)c.innerText=v.length||''}).catch(()=>{})

// ---- Local full-permission toolbox (built on the ClawsGO host-tool model) ----
function paintToolbox(){
 if(!toolInfo)return
 const tools=toolInfo.tools||[]
 if(!toolSel||!tools.some(t=>t.name===toolSel))toolSel=(tools[0]||{}).name||''
 const sel=tools.find(t=>t.name===toolSel)
 const list=tools.map(t=>'<button class="tbItem '+(t.name===toolSel?'sel':'')+'" data-a="tbPick" data-v="'+esc(t.name)+'"><b>'+esc(t.title)+'</b><small>'+esc(t.name)+' · '+esc(t.category)+'</small></button>').join('')
 const all=[...(toolInfo.runtimes||[]),...(toolInfo.installed||[])].filter(r=>r.exists)
 const runs=all.map(r=>'<span class="tbRun" title="'+esc(r.path||'')+'">'+esc(r.name)+(r.version?' · '+esc(String(r.version).split(' ')[0]):'')+'</span>').join('')
 let detail='<p class="muted">请选择工具。</p>'
 if(sel){
  detail='<div class="tbDetailHead"><div><b>'+esc(sel.title)+'</b> <code>'+esc(sel.name)+'</code></div></div>'+
   '<p>'+esc(sel.description)+'</p><div class="tbHint">JSON 参数 · '+esc(sel.args_help||'无')+'</div>'+
   '<textarea id="tbArgs" rows="7" spellcheck="false" placeholder="{\\"path\\":\\"...\\"}">'+esc(toolArgs)+'</textarea>'+
   '<div class="row"><button class="primary" data-a="tbRun" '+(toolBusy?'disabled':'')+'>'+(toolBusy?'运行中…':'运行工具')+'</button><span class="muted">智能体可自动调用工具</span></div>'+
   (toolResult?'<pre class="tbResult">'+esc(toolResult)+'</pre>':'')
 }
 $('modal').innerHTML='<div class="tbWrap"><div class="tbBanner"><b>完全权限</b><span>使用当前 Windows 账号执行，无需逐次确认。调用会记入对话，结果可能发送给模型。</span></div><div class="tbRuntimes">'+runs+'</div><div class="tbGrid"><div class="tbList">'+list+'</div><div class="tbDetail">'+detail+'</div></div><div id="warning" style="color:#c45039"></div></div>'
 translateChrome()
}
async function openToolbox(){
 toolResult='';toolBusy=false
 try{toolInfo=await api('toolbox')}catch(e){return note(e.message||String(e))}
 const c=$('toolCount');if(c)c.innerText=(toolInfo.tools||[]).length
 modal('本地工具箱','');dialog.classList.add('tbDialog');paintToolbox()
}
async function tbAction(a,v,el){
 if(a==='tbPick'){toolSel=v;toolArgs='{}';toolResult='';paintToolbox();return}
 if(a==='tbRun'){
  if(toolBusy)return
  let args;try{args=JSON.parse((toolArgs||'{}').trim()||'{}')}catch(e){toolResult='参数不是合法 JSON：'+(e.message||e);paintToolbox();return}
  if(!args||typeof args!=='object'||Array.isArray(args)){toolResult='参数必须是 JSON 对象';paintToolbox();return}
  toolBusy=true;toolResult='';paintToolbox()
  try{const r=await api('toolRun',{name:toolSel,args});toolResult=r.output||JSON.stringify(r.result||r);toolBusy=false;await sync();paintToolbox()}
  catch(e){toolBusy=false;toolResult='执行失败：'+(e.message||e);paintToolbox()}
  return
 }
}
document.addEventListener('input',e=>{if(e.target&&e.target.id==='tbArgs')toolArgs=e.target.value})
$('toolbox').onclick=openToolbox
api('toolbox').then(info=>{toolInfo=info;let c=$('toolCount');if(c)c.innerText=(info.tools||[]).length}).catch(()=>{})
