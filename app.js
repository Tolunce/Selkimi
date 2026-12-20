'use strict'
const $=s=>document.getElementById(s),esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const paths={plus:'M12 5v14M5 12h14',cube:'M12 2 3 7v10l9 5 9-5V7L12 2ZM3 7l9 5 9-5M12 12v10M7.5 4.5l9 5',monitor:'M3 4h18v13H3zM12 17v4M8 21h8M6 8l3 2-3 2M11 12h4',help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 5 2l-2 2v1M12 17h.1',folder:'M3 5h7l2 2h9v13H3zM3 10h18',file:'M6 3h8l4 4v14H6zM14 3v5h4M9 12h6M9 16h4',send:'M12 20V4M5 11l7-7 7 7',stop:'M6 6h12v12H6z',del:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7',export:'M12 3v12M7 10l5 5 5-5M4 15v5h16v-5',panel:'M3 4h18v16H3zM14 4v16',x:'M6 6l12 12M6 18 18 6',edit:'M15 5l4 4M4 20l4-1L21 6l-4-4L4 15z',refresh:'M20 10a8 8 0 1 0-1 7M20 4v6h-6',copy:'M8 8h12v13H8zM4 16V4h11',chat:'M3 4h18v13H9l-5 4V4',plan:'M5 5h14v5H5zM3 16h7v5H3zM14 16h7v5h-7zM12 10v3M6 16v-3h12v3',star:'M12 2l3 7 7 3-7 3-3 7-3-7-7-3 7-3z',clip:'M8 13l7-7a3 3 0 1 1 4 4L9 20a5 5 0 0 1-7-7L14 1M6 16l10-10',flow:'M4 5h6v5H4zM14 14h6v5h-6zM10 7h3a2 2 0 0 1 2 2v5M7 10v4a2 2 0 0 0 2 2h5',terminal:'M3 5h18v14H3zM7 9l3 3-3 3M13 15h4',tool:'M14.7 6.3a4 4 0 0 0-5.4 5.4L4 17v3h3l5.3-5.3a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.4-.6-.6-2.4z'}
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
let visibleRows=75;let id='',t=null,metrics={},busy=false,mode='auto',library=[],chosen=[],lastFeed='',draft={},epoch=0,sending=false,lastRea=null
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
if(innerWidth<=1020)document.body.classList.add('closepanel')
function note(s){if(dialog.open){$('warning').textContent=s;return}$('toast').innerText=s;$('toast').style.display='block';clearTimeout(note.tm);note.tm=setTimeout(()=>$('toast').style.display='none',4000)}
async function api(op,o={}){let r=await fetch('/api',{method:'POST',headers:{'X-Desk':key,'Content-Type':'application/json'},body:JSON.stringify({op,id,...o})});if(r.status===403)throw Error('请从桌面快捷方式重新打开');let j=await r.json();if(j.error)throw Error(j.error);return j.result}
window.onunhandledrejection=e=>note(e.reason.message)
const time=(ts,day=false)=>ts?new Date(ts*1000).toLocaleString('zh-CN',{...(day?{month:'numeric',day:'numeric'}:{}),hour:'2-digit',minute:'2-digit',hour12:false}):'—'
function meter(n,c){return '<div class="meter"><div style="width:'+Math.max(0,Math.min(100,n||0))+'%;background:'+c+'"></div></div>'}
function stats(m){
 let html=''
 for(let i=0;i<2;i++){let r=m.limits?.[i],n=r?Math.round(100-r.usedPercent):null
 let w=r?.windowDurationMins||[300,10080][i]
 html+='<div title="重置 '+time(r?.resetsAt,true)+' · 更新 '+time(m.qtime)+'">'+(i?'':'GPT ')+(w===10080?'每周':w/60+' 小时')+'剩余<b>'+(n===null?'—':n+'%')+'<small>'+(m.quotaError?'待刷新':time(r?.resetsAt,!!i)+' 重置')+'</small></b>'+meter(n,'#5168ef')+'</div>'}
 html+='<div title="DSH 本地余额快照 · '+time(m.btime,true)+'">DS 余额 · '+(m.balanceError?'待同步':((Date.now()/1000-m.btime>180?'上次 ':'')+time(m.btime)))+'<b>'+(m.balance==null?'—':(m.currency=='CNY'?'¥':esc(m.currency))+' '+Number(m.balance).toFixed(4))+'</b>'+meter(null,'')+'</div>'
 for(let [k,v] of [['CPU','cpu'],['GPU','gpu'],['内存','ram']])html+='<div title="'+esc(v==='gpu'?m.gpuName:k)+'">'+k+'<b>'+(m[v]==null?'—':m[v]+'%')+'</b>'+meter(m[v],m[v]>85?'#ec9460':'#21b69f')+'</div>'
 html+='<button data-a="refresh" title="刷新监控">'+ico('refresh')+'</button>'
 set('stats',html);$('vmCount').innerText=(m.vms||[]).filter(x=>x.state==='运行中').length+' 运行'
}
const set=(k,v)=>{let x=$(k);if(x._h!==v){x.innerHTML=v;x._h=v}}
function intro(){return '<div class="intro"><div class="hero"></div><h1>今天想完成什么？</h1><p>关联项目后，可交给 DS 检索与编码，由 GPT 审查交付。</p><div class="suggest">'+[['plan','协作完成','先评估，GPT/DS 分工','team'],['star','深度分析','GPT 高强度推理','gpt'],['file','快速整理','DS Flash 低消耗','ds']].map(([i,a,b,m])=>'<button data-a="template" data-v="'+m+'">'+ico(i)+'<b>'+a+'</b><small>'+b+'</small></button>').join('')+'</div></div>'}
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
 const name=m.persona||(ds?'肥鱼':m.who==='GPT'?'龙妈':m.who)
 return '<div class="message '+(mine?'mine ':'')+(wf?'wf '+(ds?'wf-ds':'wf-gpt'):'')+'" data-who="'+esc(m.who)+'">'+
  (mine?'':'<div class="meta">'+chatMascot(m,i===total-1,busy,status)+esc(name)+(m.persona?'<span class="roleChip">'+esc(m.who)+'</span>':'')+'<small>'+messageMeta(m,ds)+'　'+time(m.at)+'</small></div>')+
  '<div class="bubble">'+formatted(m.text||'')+'</div>'+
  (m.partial?'<span class="waiting">'+(busy?'处理中…':'已中断')+'</span>':!mine?'<button class="mini" data-a="copy" data-v="'+i+'">'+ico('copy')+'复制</button><button class="mini" data-a="toSSH" data-v="'+i+'">转入 SSH 草稿</button>':'')+'</div>'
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
 if(x.error)h+='<div class="error bad">'+esc(x.error)+' <button data-a="reuse">取回提问</button></div>'
 $('feed').innerHTML=h||intro();$('feed').style.marginBlock=h?'0':'auto'
 if(near||x.messages.at(-1)?.who==='我')s.scrollTop=s.scrollHeight
}
function gptRecoveryHTML(x){
 const on=!!x.gptAutoResume, st=x.gptAutoState||{}
 let detail='未开启：开启后，本机运行期间若 GPT 额度耗尽，肥鱼会等待恢复，自动整理当前问题现状与总结交给 GPT，让它自动续接。'
 if(on){
  if(x.goalRun)detail='持续目标模式由现有目标调度器恢复；此选项在目标模式下不触发。'
  else if(st.phase==='waiting')detail='等待 GPT 额度恢复；恢复后肥鱼会自动整理交接并让 GPT 续接。'
  else if(st.phase==='queued')detail='GPT 额度已恢复：已排队，肥鱼即将整理交接并让 GPT 续接。'
  else if(st.phase==='running')detail='GPT 额度已恢复：肥鱼正在整理现状与总结，随后 GPT 将自动续接。'
  else if(st.phase==='done')detail='上次额度恢复后，已由肥鱼整理交接、GPT 自动续接完成。'
  else if(st.phase==='stopped')detail='自动续接已停止；可取消后再次勾选重试。'
  else if(st.phase==='error')detail='上次自动续接失败：'+(st.message||'未知错误')+'；可取消后再次勾选重试。'
  else if(st.phase==='goal_managed')detail='持续目标模式由现有目标调度器恢复；此选项在目标模式下不触发。'
  else detail='已开启：GPT 因额度耗尽回退给肥鱼后，恢复时会自动整理现状并续接。'
  if(st.resetAt&&st.phase==='waiting')detail+=' 预计 '+new Date(st.resetAt*1000).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'})+' 恢复。'
 }
 return '<div class="recoveryBox '+(on?'on':'')+'"><button class="recoveryOpt" type="button" data-a="gptAutoResume" data-v="'+(on?'0':'1')+'" aria-pressed="'+(on?'true':'false')+'" '+(x.goalRun?'disabled':'')+'><span class="recoveryTick" aria-hidden="true">✓</span><span class="recoveryText"><b>GPT 额度恢复后自动续接</b><small>'+esc(detail)+'</small></span></button><small class="recoveryFootnote">本机开启期间由肥鱼检测、整理现状与总结，再让 GPT 自动续接。可随时勾选或取消。</small></div>'
}
let liveSwitch=false

const EN={"新建任务": "New task", "任务列表": "Tasks", "工作流": "Workflows", "工具箱": "Toolbox", "技能库": "Skills", "虚拟机": "Virtual machines", "使用说明": "Help", "本地服务在线": "Local service online", "正在连接": "Connecting…", "请从桌面重新打开": "Reopen from the desktop shortcut", "请从桌面快捷方式重新打开": "Reopen from the desktop shortcut", "语言设置": "Language settings", "界面语言": "Interface language", "回复语言": "Reply language", "跟随输入（自动）": "Follow input (auto)", "跟随输入": "Follow input", "保存并刷新": "Save and reload", "界面与回复语言": "Interface & reply language", "模型回复语言": "Model reply language", "界面语言会立即刷新页面；模型回复语言应用于全部 GPT/DS 子模型，包括协作、工作流与自动续接。": "UI language reloads the page. Reply language applies to all GPT/DS submodels (collaboration, workflows and auto-resume).", "中文": "Chinese", "English": "English", "自动": "Auto", "协作": "Team", "手动": "Manual", "切换模型 ▾": "Models ▾", "目标": "Goal", "项目与权限": "Project & permissions", "技能": "Skills", "完全访问": "Full access", "选择本轮图片": "Choose image for this turn", "更改图片": "Change image", "描述你的任务，或粘贴需要处理的材料…": "Describe your task or paste the material to work on…", "发送": "Send", "停止任务": "Stop task", "刷新监控": "Refresh metrics", "项目文件": "Project files", "关联项目": "Link project", "打开目录": "Open folder", "解除关联": "Unlink", "本任务用量": "Task usage", "已报告的输入与输出 Tokens": "Reported input and output tokens", "方案与进度": "Plan & progress", "执行进度": "Progress", "本地判断分工": "Local routing", "生成回复": "Generate reply", "项目交付包": "Deliverable packages", "查看 ZIP": "View ZIP", "查看进度": "View progress", "打开新项目": "Open new project", "继续目标": "Continue goal", "持续目标 · 第 ": "Goal · round ", " 轮": "", "任务评估：": "Assessment: ", "直接输入项目名，自动定位并读取。": "Type a project name to locate and read it.", "已检索 ": "Indexed ", " 个源码文件": " source files", "等待响应": "waiting for response", "已接收 ": "received ", " 字符": " chars", " 秒": " s", "本地判断": "local assessment", "按需分工": "on demand", "每周剩余": "Weekly remaining", "小时剩余": "h remaining", "每周": "Weekly", "小时": "h", "剩余": " left", "重置": "reset", "待刷新": "pending", "待同步": "pending", "上次 ": "last ", "内存": "Memory", "进行中": "in progress", "排队中": "queued", "已完成": "Done", "需修改": "Needs revision", "已停止": "Stopped", "异常": "Error", "待开始": "Not started", "待审查": "Pending review", "目标等待": "Goal waiting", "已中断": "Interrupted", "停止中": "Stopping", "删除任务": "Delete task", "导出对话": "Export conversation", "选择项目文件夹": "Choose project folder", "刷新": "Refresh", "继续": "Continue", "取消": "Cancel", "关闭": "Close", "复制": "Copy", "转入 SSH 草稿": "To SSH draft", "选中的任务": "Selected task", "技能已选": "Skills selected", "当前服务仍是旧版，下次启动工作台后可在运行中切换": "The running service is older; restart the workbench to enable live switching", "GPT 规划 → DS 执行 → GPT 验收": "GPT plans → DS executes → GPT reviews", "默认": "default", "自动（按需求判断）": "Auto (decide per task)", "语言": "Language", "GPT 额度恢复后自动续接": "Auto-resume GPT after quota recovery", "未开启：开启后，本机运行期间若 GPT 额度耗尽，肥鱼会等待恢复，自动整理当前问题现状与总结交给 GPT，让它自动续接。": "Off. When enabled, if GPT runs out of quota while Tolunce is running, DS waits for recovery, summarizes the current state, and lets GPT auto-resume.", "持续目标模式由现有目标调度器恢复；此选项在目标模式下不触发。": "Goal mode uses its existing scheduler; this option is inactive in goal mode.", "等待 GPT 额度恢复；恢复后肥鱼会自动整理交接并让 GPT 续接。": "Waiting for GPT quota to recover. Once it does, DS will summarize the handoff and GPT will continue.", "GPT 额度已恢复：已排队，肥鱼即将整理交接并让 GPT 续接。": "GPT quota is back: queued. DS will summarize the handoff and then GPT will continue.", "GPT 额度已恢复：肥鱼正在整理现状与总结，随后 GPT 将自动续接。": "GPT quota is back: DS is writing the status summary; GPT will continue next.", "上次额度恢复后，已由肥鱼整理交接、GPT 自动续接完成。": "After the last quota recovery, DS handed off and GPT auto-resumed successfully.", "自动续接已停止；可取消后再次勾选重试。": "Auto-resume was stopped. Toggle off then on to retry.", "上次自动续接失败：": "Last auto-resume failed: ", "；可取消后再次勾选重试。": "; toggle off then on to retry.", "已开启：GPT 因额度耗尽回退给肥鱼后，恢复时会自动整理现状并续接。": "On. If GPT falls back to DS because of quota, it will automatically receive a DS handoff and resume after recovery.", "本机开启期间由肥鱼检测、整理现状与总结，再让 GPT 自动续接。可随时勾选或取消。": "While Tolunce is running, DS detects recovery and summarizes the state for GPT to auto-resume. Toggle freely.", " 预计 ": " expected ", " 恢复。": " recovery.", "未知错误": "unknown error", "外部": "External", "API 模型": "API models", "外部模型（Gemini / Claude / Qwen 等）": "External model (Gemini / Claude / Qwen…)", "未选择外部模型": "No external model selected", "外部 API 模型": "External API model", "API 模型设置": "API model settings", "保存 API 配置": "Save API settings"}
const I18N_KEYS=Object.keys(EN).sort((a,b)=>b.length-a.length)
const I18N_SKIP='#feed,#list,#project,#deliveries,#scroll,#msg,script,style'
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
 const lb=$('language');if(lb)lb.innerText='🌐 '+trText('语言')
}

async function openApiModels(){
 let data;try{data=await api('externalConfig')}catch(e){return note(e.message||String(e))}
 let html='<h3>外部模型 API 设置</h3><p class="muted">密钥只保存在本机 DualDeskData/providers.json。支持 Gemini、Claude、Qwen（通义千问）原生接口，以及 OpenAI 兼容服务。保存后可在“切换模型”中选择外部模型。</p>'
 for(const p of data.providers){
  const k='api-key-'+p.id,b='api-base-'+p.id,m='api-models-'+p.id,c='api-clear-'+p.id
  html+='<section class="apiProvider" data-api="'+esc(p.id)+'"><h4>'+esc(p.label)+'</h4>'+'<label class="modelField"><span>API Key'+(p.hasKey?'（已保存，留空保持）':'')+'</span><input id="'+k+'" type="password" autocomplete="off" placeholder="'+(p.hasKey?'已保存，留空不改':'粘贴你的 API Key')+'"></label>'+'<label class="modelField"><span>Base URL</span><input id="'+b+'" type="text" value="'+esc(p.baseUrl)+'" placeholder="'+esc(p.defaultBaseUrl)+'"></label>'+'<label class="modelField"><span>模型（每行或逗号分隔）</span><textarea id="'+m+'" rows="3">'+esc(p.modelsText)+'</textarea></label>'+(p.hasKey?'<label><input type="checkbox" id="'+c+'"> 清除已保存的密钥</label>':'')+'</section>'
 }
 html+='<p class="muted">自定义 OpenAI 兼容服务举例：DeepSeek API（https://api.deepseek.com/v1）、Kimi（https://api.moonshot.cn/v1）、智谱 GLM（https://open.bigmodel.cn/api/paas/v4）、Grok（https://api.x.ai/v1）、OpenRouter（https://openrouter.ai/api/v1）。模型名以服务商当前目录为准，可随时编辑。</p><div class="row"><button class="primary" id="saveApis">保存 API 配置</button></div>'
 modal('API 模型设置',html)
 $('saveApis').onclick=async e=>{
  e.target.disabled=true
  try{
   const rows=[...document.querySelectorAll('.apiProvider')].map(sec=>{const id=sec.dataset.api;return {id,apiKey:sec.querySelector('input[type=password]').value,baseUrl:sec.querySelector('input[type=text]').value,modelsText:sec.querySelector('textarea').value,clearKey:!!sec.querySelector('input[type=checkbox]')?.checked}})
   await api('saveExternalConfig',{providers:rows});dialog.close();await sync();note('API 配置已保存。打开“切换模型”选择外部模型即可使用。')
  }catch(err){$('warning').textContent=err.message||String(err);e.target.disabled=false}
 }
}

function openLanguage(){
 const en=uiLang==='en'
 const title=en?'Language settings':'语言设置'
 const html='<div class="languagePanel"><label class="modelField"><span>'+ (en?'Interface language':'界面语言') +'</span><select id="uiLangPick"><option value="zh">中文</option><option value="en">English</option></select></label>'+'<label class="modelField"><span>'+ (en?'Model reply language':'模型回复语言') +'</span><select id="replyLangPick"><option value="auto">'+ (en?'Follow input (auto)':'跟随输入（自动）') +'</option><option value="zh">中文</option><option value="en">English</option></select></label>'+'<p class="muted">'+ (en?'UI language reloads the page. Reply language applies to all GPT/DS submodels (collaboration, workflows and auto-resume).':'界面语言会立即刷新页面；模型回复语言应用于全部 GPT/DS 子模型，包括协作、工作流与自动续接。') +'</p><div class="row"><button class="primary" id="langSave">'+ (en?'Save and reload':'保存并刷新') +'</button></div></div>'
 modal(title,html);$('uiLangPick').value=uiLang;$('replyLangPick').value=replyLang
 $('langSave').onclick=async e=>{e.target.disabled=true;try{await api('setLanguage',{ui:$('uiLangPick').value,reply:$('replyLangPick').value});location.reload()}catch(err){$('warning').textContent=err.message||String(err);e.target.disabled=false}}
}
function render(d){
 liveSwitch=!!d.liveSwitch
 if(d.language){uiLang=d.language.ui==='en'?'en':'zh';replyLang=d.language.reply||'auto';document.documentElement.lang=uiLang==='en'?'en':'zh-CN';let lb=$('language');if(lb)lb.innerText=uiLang==='en'?'🌐 Language':'🌐 语言'}
 let x=t=d.current;id=x.id;metrics=d.metrics;stats(metrics)
 if(pendingReloadDraft&&pendingReloadDraft.id===id){if(!$('msg').value&&pendingReloadDraft.msg)$('msg').value=pendingReloadDraft.msg;if(pendingReloadDraft.draft)Object.assign(draft,pendingReloadDraft.draft);pendingReloadDraft=null;try{sessionStorage.removeItem('tolunce-reload-draft')}catch(e){}}
 $('live').innerText='本地服务在线';$('count').innerText=d.skillCount;$('num').innerText=d.tasks.length
 busy=['排队中','进行中','停止中'].includes(x.status);mode=x.mode;chosen=x.skills
 if(wfList.length)$('workflowCount').innerText=wfList.length
 set('list',d.tasks.map(a=>'<button data-a="switch" data-v="'+a.id+'" class="'+(a.id===id?'sel':'')+'" title="'+esc(a.title)+' · '+a.status+'">'+(a.status==='进行中'?'<em></em>':ico('chat'))+'<span>'+esc(a.title)+'</span></button>').join(''))
 set('rename','<span>'+esc(x.title)+'</span>'+ico('edit'));$('status').innerText=x.status;$('status').className=busy?'blue':x.error?'bad':x.status==='已完成'?'green':''
 if(authorizedRoot!==x.project){projectScope='none';authorizedRoot=''}
 $('scopeBadge').hidden=false;$('scopeBadge').innerText=projectScope==='none'?(x.access==='manual'?'手动权限':'完全访问'):projectScope==='write'?'审后写入':'仅检索'
 $('send').innerHTML=ico(busy?'stop':'send');$('send').style.background=busy?'#e15454':'';$('send').title=busy?'停止':'发送'
 for(let n of ['pick','rename','del'])$(n).disabled=busy
 modes();showFeed(x)
 let a=x.steps,n=a.filter(s=>s.state==='已完成').length
 const autoInfo=(x.autoSkills||[]).length?'<p class="muted"><b>自动技能：</b>'+esc((x.autoSkills||[]).map(s=>s.name).join('、'))+'</p>':''
 let assess=x.assessment?'<p class="muted"><b>任务评估：</b>'+esc((x.assessment.source||'')+' · '+({simple:'简单',medium:'中等',complex:'复杂'}[x.assessment.complexity]||x.assessment.complexity||'')+' · '+({ds:'仅 DS',gpt:'仅 GPT',team:'GPT + DS 分工'}[x.assessment.outcome]||x.assessment.outcome||'')+(x.assessment.why?' · '+x.assessment.why:''))+'</p>':''
 const canPlan=!x.goalRun&&x.project&&x.route==='handoff'&&!busy&&['异常','已停止','已中断','方案就绪','需修改'].includes(x.status)
 const proposal=x.proposal
 const planButton=canPlan?'<button class="block" data-a="previewPlan">'+(proposal?.planner==='GPT'?'用 GPT 重新规划':'请 GPT 定制方案')+'</button>':''
 const tasks=proposal?'<div class="proposal"><small>'+esc(proposal.planner||'DS')+' · 建议方案</small><b>'+esc(proposal.goal)+'</b><ol>'+proposal.actions.map(item=>
  '<li><strong>'+esc(item.title)+'</strong>'+(item.file?'<code>'+esc(item.file)+'</code>':'')+'<small>验收 · '+esc(item.check)+'</small></li>').join('')+'</ol>'+
  (proposal.missing?'<p>待确认 · '+esc(proposal.missing)+'</p>':'')+'</div>':''
 const stages=a.map((s,i)=>'<div class="step '+(s.state==='已完成'?'done':s.state==='进行中'?'run':'')+'"><span class="dot">'+(s.state==='已完成'?'✓':i+1)+'</span><div><strong>'+esc(s.title)+'</strong>'+(s.instruction?'<small class="detail">'+esc(s.instruction)+'</small>':'')+'<span class="chip">'+esc(s.who)+'</span><small>'+esc(s.state)+'</small></div></div>').join('')
 $('send').disabled=!!x.goalRun&&!busy
 $('goal').innerText=x.goalRun?'停止目标':'目标'
 $('goal').disabled=busy&&!x.goalRun
 $('goal').setAttribute('aria-checked',(x.goalRun||(!busy&&goalSelected))?'true':'false')
 $('goal').title=x.goalRun?'点击停止持续目标（不再调度下一轮）':goalSelected?'已勾选：点击发送将启动持续目标；再次点击可取消':'勾选后，点击发送将启动持续目标（自动多轮推进，会连续消耗额度）'
 const runningStep=x.steps.find(s=>s.state==='进行中')
 const elapsed=runningStep&&busy?Math.max(0,Math.floor(Date.now()/1000-(runningStep.started||x.started||Date.now()/1000))):0
 const liveStep=runningStep&&busy?'<p class="muted">'+esc(runningStep.who)+' '+esc(runningStep.effort||'')+' · '+elapsed+' 秒'+(runningStep.received?' · 已接收 '+runningStep.received+' 字符':' · 等待响应')+'</p>':''
 const goalInfo=x.goalRun?'<div class="proposal"><b>持续目标 · 第 '+x.goalRun.round+' 轮</b><p>'+esc(x.goalRun.question)+'</p>'+(!busy?'<button data-a="continueGoal">继续目标</button>':'')+'</div>':''
 const wr=x.workflowRun
 const wfInfo=wr?'<div class="proposal wfInfo"><b>自定义工作流 · '+esc(wr.name||'')+'</b><p>'+esc(wr.tier==='simple'?'语言描述档':'高级画布档')+' · 第 '+esc(wr.round||1)+' 轮'+(wr.status==='running'?' · 运行中':wr.status==='已完成'?' · 已完成':wr.status==='需修改'?' · 需修改':wr.status==='已停止'?' · 已停止':'')+'</p></div>':''
 const branches=(x.branches||[]).map((b,i)=>'<div class="proposal"><b>'+esc(b.title)+'</b><p>'+esc(b.evidence)+'</p><small>'+esc(b.check)+'</small><button data-a="openBranch" data-v="'+i+'">打开新项目</button><button data-a="openProgress" data-v="'+i+'">查看进度</button></div>').reverse().join('')
 const notice=(x.takeover?'<p class="chip">'+esc(x.takeover)+'</p>':'')+(x.packages?.at(-1)?.branchError?'<p>'+esc(x.packages.at(-1).branchError)+'</p>':'')
 set('progress',wfInfo+liveStep+notice+goalInfo+branches+planButton+assess+autoInfo+tasks+(a.length?'<div class="row"><b>执行进度 '+n+' / '+a.length+'</b></div>'+meter(100*n/a.length,'#4c64f0')+stages:'<p class="muted">发送需求后显示实际方案和分工。</p>')+(busy?'<button class="block bad" data-a="stop">停止任务</button>':''))
 set('gptRecovery',gptRecoveryHTML(x))
 set('project','<b>项目文件</b>'+(x.project?'<p class="muted">'+esc(x.project)+'</p>'+(x.indexedFiles!=null?'<small>已检索 '+x.indexedFiles+' 个源码文件</small><br>':'')+'<button class="mini" data-a="folder">打开目录</button><button class="mini" data-a="detach">解除关联</button>':'<p class="muted">直接输入项目名，自动定位并读取。</p><button class="block" data-a="pick">'+ico('folder')+'关联项目</button>')+(x.changes.length?'<p>'+esc(x.changes.at(-1).files.join('、'))+'</p><button class="block" data-a="undo">撤回上一步文件修改</button>':''))
 if(x.packages?.length){
  const html=x.packages.slice().reverse().map((p,i)=>'<div class="packageRow"><span class="chip">'+esc(p.state)+'</span><small>'+Number(p.chars)+' 字符回传</small><button class="mini" data-a="package" data-v="'+esc(p.id)+'">查看 ZIP</button>'+(!i&&['待审查','可选复核'].includes(p.state)&&!busy?'<button class="block" data-a="resumeReview">'+(p.write?'继续审查并写入':p.state==='可选复核'?'请 GPT 复核':'继续审查')+'</button>':'')+'</div>').join('')
  set('deliveries','<b>项目交付包</b>'+html)
 }else set('deliveries','')
 let usage=['GPT','DS','LOCAL'].map(w=>{let f=x.messages.filter(m=>m.who===w&&m.usage);return '<div class="row"><span>'+w+' <small class="muted">'+f.length+' 次</small></span><b>'+f.reduce((v,m)=>v+(m.usage.totalTokens||0),0).toLocaleString()+'</b></div>'}).join('')
 set('usage','<b>本任务用量</b><p class="muted">已报告的输入与输出 Tokens</p>'+usage)
 set('tags',(pendingWorkflow?'<button class="chip wfChip" data-a="dropWorkflow" title="点击取消本次工作流">▶ 工作流 · '+esc(pendingWorkflow.name)+' ×</button>':'')+chosen.map((s,i)=>'<button class="chip blue" data-a="drop" data-v="'+s+'">'+esc(library.find(l=>l.id===s)?.name||'技能 '+(i+1))+' ×</button>').join(''))
 if(chosen.length&&!library.length)api('skills').then(l=>library=l)
 translateChrome()
 checkUiRevision(d)
}
function checkUiRevision(d){
 if(!d.uiRevision)return
 if(!seenUiRevision){seenUiRevision=d.uiRevision;return}
 if(d.uiRevision!==seenUiRevision){seenUiRevision=d.uiRevision;updatePending=true}
 if(updatePending&&!busy&&!sending&&!dialog.open){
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
 const depth='GPT '+settingLabel(t.gptEffort||'auto')+' / DS '+settingLabel(t.dsEffort||'auto')
 $('explain').innerText=w?'GPT 规划 → DS 执行 → GPT 验收 · '+depth:{auto:'ClawRouter · 按需分工 · '+depth,gpt:(t.gptModel||'Codex 默认')+' · '+settingLabel(t.gptEffort||'auto'),ds:(t.dsModel||'DeepSeek Flash')+' · '+settingLabel(t.dsEffort||'auto'),local:'本机推理',external:(t.extModel||'未选择外部模型')+' · 外部 API 模型',team:'GPT 规划 → DS 执行 → GPT 验收 · '+depth}[mode]
 if(busy&&!liveSwitch)$('explain').innerText='下次启动工作台后支持运行中切换'
 else if(busy||t.goalRun)$('explain').innerText+=(mode==='ds'&&t.route==='handoff'?' · 暂存后需 GPT 复核':' · 下次调用生效')
 if(pendingWorkflow&&!busy&&!t.goalRun)$('explain').innerText='工作流：'+pendingWorkflow.name+' · 下一条消息按此流程执行'
}

let pollTimer=null
function schedulePoll(){if(pollTimer)clearTimeout(pollTimer);pollTimer=setTimeout(poll,busy?360:2500)}
async function sync(){const n=++epoch;try{let d=await api('state');if(n===epoch)render(d)}catch(e){$('live').innerText='请从桌面重新打开'}finally{schedulePoll()}}
async function poll(){await sync()}
function switchTo(k){draft[id]=$('msg').value;id=k;$('msg').value=draft[id]||'';projectScope='none';authorizedRoot='';pendingWorkflow=null;goalSelected=false;sync()}
async function send(goal=false){
 if(sending||!t||(!busy&&t.goalRun))return
 if(busy){await api('stop');return sync()}
 let text=$('msg').value.trim();if(!text){if(goal)$('msg').placeholder='输入要持续推进的目标后点击发送（可再次点击目标方框取消勾选）';return $('msg').focus()}
 const write=projectScope==='write'
 sending=true
 try{await api('send',{text,goal,mode:!goal&&projectScope==='none'?mode:'team',skills:chosen,write,projectScope,authorizedRoot,workflowId:!goal&&pendingWorkflow?pendingWorkflow.id:undefined});$('msg').value='';projectScope='none';authorizedRoot='';goalSelected=false;await sync()}finally{sending=false}
}
$('goal').onclick=async()=>{if(t?.goalRun){await api('stop');goalSelected=false;return sync()}if(busy)return;goalSelected=!goalSelected;await sync()};$('send').onclick=()=>send(goalSelected&&!t?.goalRun);$('msg').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();if(!busy)send(goalSelected&&!t?.goalRun)}}
$('new').onclick=async()=>switchTo(await api('new'))
document.onkeydown=e=>{if(e.ctrlKey&&e.key==='k'&&!dialog.open){e.preventDefault();$('new').click()}}
$('rename').onclick=async()=>{let value=prompt('任务名称',t.title);if(value)await api('rename',{value});sync()}
$('del').onclick=async()=>{if(confirm('删除本地任务和聊天记录？不改变项目文件。')){await api('delete');switchTo('')}}
$('side').onclick=$('hide').onclick=()=>document.body.classList.toggle('closepanel')
$('export').onclick=()=>{let a=document.createElement('a');a.download=t.title.replace(/[^\w\u4e00-\u9fa5]/g,'_')+'.md';a.href=URL.createObjectURL(new Blob([t.messages.map(m=>'## '+m.who+'\n\n'+m.text).join('\n\n')],{type:'text/markdown'}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}
$('attach').onclick=()=>$('file').click()
$('file').onchange=async e=>{let f=e.target.files[0];if(!f)return;e.target.value='';if(f.size>80000)return note('文本材料过长，请先节选');let v=$('msg').value+'\n材料 '+f.name+'\n'+await f.text();if(v.length>20000)return note('输入上限 20000 字符');$('msg').value=v}

function modal(title,html){dialog.classList.remove('wfDialog','tbDialog');$('title').innerText=title;$('modal').innerHTML=html+'<div id="warning" style="color:#c45039"></div>';dialog.showModal()}
 translateChrome()
$('close').onclick=()=>dialog.close()
$('skills').onclick=$('choose').onclick=async()=>{
 library=await api('skills')
 modal('技能库 · '+library.length,'<div class="row"><input class="grow" id="search" placeholder="搜索技能、说明或路径"><select id="source"><option value="">全部来源</option>'+[...new Set(library.map(x=>x.source))].map(o=>'<option>'+o+'</option>').join('')+'</select><button data-a="zip">导入 ZIP</button><button data-a="reacheck">REA 文件检查</button><button data-a="rescan">刷新</button></div><p class="muted">来自 C:\ai-lib 的技能与导入项 · 可选 3 项，按需提取说明节选。脚本及插件不自动运行。</p><div id="results"></div>')
 $('search').oninput=$('source').onchange=()=>{visibleRows=75;filter()};filter()
}
function filter(){
 let q=$('search').value.toLowerCase(),source=$('source').value
 let found=library.filter(k=>(!source||k.source===source)&&(k.name+k.path+k.desc).toLowerCase().includes(q));$('results').innerHTML=found.slice(0,visibleRows).map(k=>'<div class="option"><div class="row"><b><span class="chip">'+esc(k.source)+'</span>'+esc(k.name)+'</b><div style="display:flex;flex-shrink:0"><button data-a="viewskill" data-v="'+k.id+'">查看</button><button class="'+(chosen.includes(k.id)?'chip blue':'primary')+'" data-a="skill" data-v="'+k.id+'">'+(chosen.includes(k.id)?'移除':'选用')+'</button></div></div><p>'+esc(k.desc)+'</p><p>'+esc(k.path)+'</p></div>').join('')+(found.length>visibleRows?'<button class="block" data-a="more">继续显示 · 共 '+found.length+' 条</button>':'')||'无匹配结果'
}
async function vmPanel(command=''){
 const hosts=await api('hosts')
 modal('虚拟机与 SSH',(metrics.vms||[]).map(v=>'<div class="option"><div class="row"><b>'+esc(v.name)+'</b><div><span class="chip">'+v.state+'</span>'+(v.state==='路径失效'?'':(v.state==='运行中'?'<button data-a="ip" data-v="'+v.id+'">获取 IP</button>':'')+'<button data-a="vm" data-v="'+v.id+'-open">打开</button><button data-a="vm" data-v="'+v.id+'-'+(v.state==='运行中'?'suspend':'start')+'">'+(v.state==='运行中'?'挂起':'启动')+'</button>')+'</div></div><p>'+esc(v.path)+'</p></div>').join('')+'<h3>Ubuntu 终端</h3><div class="row"><input class="grow" id="host" list="hosts" placeholder="SSH 别名或 user@IP"><datalist id="hosts">'+hosts.map(i=>'<option>'+esc(i)+'</option>').join('')+'</datalist><input id="port" style="width:85px" placeholder="端口"><button data-a="terminal">登录终端 ↗</button></div><p class="muted">首次连接请先在终端核对主机指纹。命令回传需要免密 SSH 登录，不会自动发送给模型。请逐行核对后执行。</p><textarea id="cmd" rows="3" placeholder="例如 uname -a"></textarea><div class="row"><button data-a="back">将输出带回对话草稿</button><button data-a="exec" class="primary">执行并回传</button></div><pre id="console">等待连接</pre>')
 $('host').value=localStorage.hostDesk||'';$('port').value=localStorage.portDesk||'';$('cmd').value=command
}
$('vms').onclick=()=>vmPanel()
$('help').onclick=()=>modal('使用说明','<h3>模型与调度</h3><p>自动模式使用 ClawRouter 的本地评分器和中文意图规则，模糊任务再让 DS Flash 判断。简单项目定位可按需请 GPT 复核。代码写入需 GPT 审查。协作由 GPT 规划，DS 按任务需要执行，GPT 验收。DS 与 GPT 的思考深度可各自选择“自动”或固定档位；自动档按任务复杂度与当前环节判断，默认不再是固定 Max/xhigh。手动设置优先，消息里也可明确要求“DS 用高思考 / GPT 用低思考”。备选项目仅复制可检索文件，数据和环境需另行核对。输入任务点目标可持续推进；临时超时、输出校验失败、审查调用失败或连续反馈相同会自动修复/退避重试并进入下一轮，重启应用也会恢复未停止的目标。只有真正达标、需要用户提供材料/授权、需要人工处理的数据/安全错误，或你主动停止时才会等待。每次只运行一个任务，可新建任务排队。停止不会撤回已完成的修改。</p><h3>REA 文件检查</h3><p>技能库中的「REA 文件检查」可以对本机单个文件运行 REA 静态检查并显示报告。报告可插入对话草稿，再选择「REA 文件分析」技能让模型解读。REA 分析在本机进行，不会上传文件；原生代码反编译还需要本机安装 Ghidra、IDA 等引擎。</p><h3>文件与上下文</h3><p>对话仅传入近期摘要式摘录。切换到 DS 或协作时，会略过原先 GPT 专属轮次的问答。完全访问默认开启。输入项目名即可自动定位和持续读取，明确要求改动时审查后写入。仅支持小型 UTF-8 文本和代码，全目录检索，每次最多 12 个目标。Python 和 JSON 文件会做语法检查。执行结果请自行复核。</p><h3>本地工具箱与自动技能</h3><p>工具箱在你当前 Windows 用户权限下直接读写任意本地文件、执行 PowerShell / Python / Node / Git / FFmpeg / GH 和 REA 静态检查；无需逐次确认。GPT、DS 和自定义工作流子智能体会自动调用工具；每条调用/差异都会显示在对话框里。技能库会自动按任务匹配、加载内部 SKILL.md，无需手动选择技能。读取到的本机内容会进入模型请求，敏感材料请自行判断。</p><h3>隐私和用量</h3><p>聊天记录与修改备份保存在 %LOCALAPPDATA%\\\\DualDeskData。选定模型会收到请求、近期上下文和所选技能片段。请勿发送隐私或机密。GPT 限额约 90 秒更新，DS 余额取自 DSH 本地记录，可能滞后，需保持 DSH 同步。CPU 和 NVIDIA GPU 每约 3 秒更新。额度以各平台结算为准。</p>')
$('language').onclick=openLanguage
$('apiModels').onclick=openApiModels
document.addEventListener('click',async e=>{
 const el=e.target.closest('button');if(!el)return
 let {a,v,m}=el.dataset
 if(a==='gptAutoResume'){await api('gptAutoResume',{value:v==='1'});await sync();return}
 if(a==='dropWorkflow'){pendingWorkflow=null;return sync()}
 if(a&&a.startsWith('wf'))return wfAction(a,v,el)
 if(a&&a.startsWith('tb'))return tbAction(a,v,el)
  if(m){if(busy&&!liveSwitch)return note('当前服务仍是旧版，下次启动工作台后可在运行中切换');await api('mode',{value:m});await sync();return}
  if(a==='reacheck'){
   el.disabled=true
   try{
    const report=await api('reacheck')
    if(!report)return
    lastRea=report
    modal('REA 文件检查 · '+report.name,'<p class="muted">报告由本机 REA 生成，是静态证据，不能据此确定运行时行为。需要解读时可插入对话草稿，再选择「REA 文件分析」技能提问。</p>'+(report.ok?'':'<p class="bad">REA 未能完整检查该文件，请看下方说明。</p>')+'<div class="row"><button class="primary" data-a="useRea">插入对话草稿</button></div><pre style="white-space:pre-wrap;max-height:55vh;overflow:auto;background:#f5f7ff;padding:12px;font-size:12px">'+esc(report.text)+'</pre>')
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
 if(a==='template'){await api('mode',{value:v});$('msg').placeholder={team:'说明目标和交付要求，GPT 会规划并交给 DS 执行…',gpt:'输入需要深入分析的问题…',ds:'粘贴要提取、分类或整理的材料…'}[v];$('msg').focus();return sync()}
 if(a==='pick')return $('pick').click()
 if(a==='refresh'){el.disabled=true;setTimeout(()=>el.disabled=false,6000);note('正在刷新额度和系统状态');await api('refresh')}
 if(a==='copy'){await navigator.clipboard.writeText(t.messages[v].text);return note('已复制')}
 if(a==='reuse')$('msg').value=t.messages.findLast(m=>m.who==='我')?.text||''
 if(a==='toSSH')return vmPanel(t.messages[v].text)
 if(a==='stop'||a==='detach'||a==='folder'){await api(a);if(a==='detach'){projectScope='none';authorizedRoot=''}}
 if(a==='package')await api('package',{package:v})
 if(a==='continueGoal'){await api(a);return sync()}
 if(a==='previewPlan'){el.disabled=true;try{await api('previewPlan');await sync()}finally{el.disabled=false};return}
 if(a==='resumePatch'){el.disabled=true;try{await api('resumePatch');await sync()}finally{el.disabled=false};return}
 if(a==='openBranch'||a==='openProgress'){await api('openBranch',{index:Number(el.dataset.v),progress:a==='openProgress'});return}
 if(a==='resumeReview')await api('resumeReview')
 if(a==='undo'&&confirm('将恢复上一步备份，并移除该步新建且未变动的文件。确定撤回？'))await api('undo')
 if(a==='skill'||a==='drop'){
 let value=chosen.includes(v)?chosen.filter(s=>s!==v):[...chosen,v];if(value.length>3)return note('最多选择 3 个技能')
 await api('select',{value});chosen=value;if(dialog.open)filter()
 }
 if(a==='more'){visibleRows+=100;filter();return}
 if(a==='viewskill'){
  let txt=await api('viewskill',{value:v}),box=el.closest('.option'),old=box.querySelector('pre')
  if(old){old.remove();return}
  let pre=document.createElement('pre');pre.style.cssText='white-space:pre-wrap;background:#f5f7ff;padding:12px;font-size:12px';pre.innerText=txt;box.appendChild(pre);return
 }
 if(a==='zip'){
  el.disabled=true;try{let n=await api('import');if(n!=null){dialog.close();await $('skills').onclick();note('已新增 '+n+' 份技能说明。')}}finally{el.disabled=false}
  return
 }
 if(a==='rescan'){library=await api('skills',{refresh:true});filter();$('title').innerText='技能库 · '+library.length}
 if(a==='ip'){let addr=await api('vm',{vm:v,kind:'ip'});let u=$('host').value.split('@');$('host').value=(u.length===2?u[0]+'@':'')+addr;note('已填入地址，请核对 SSH 用户名。');return}
 if(a==='vm'){let [vm,kind]=v.split('-');if(!confirm('确认'+el.innerText+' '+metrics.vms.find(x=>x.id===vm).name+'？'))return
 el.disabled=true;try{await api('vm',{vm,kind});await sync();dialog.close();await vmPanel()}finally{el.disabled=false}}
 if(a==='exec'||a==='terminal'){
 let host=$('host').value.trim(),port=$('port').value.trim(),command=$('cmd').value
 if(!host)return note('请输入 SSH 主机')
 if(a==='exec'&&!confirm('请确认在 '+host+' 上执行以下命令\n\n'+command))return
 localStorage.hostDesk=host;localStorage.portDesk=port;el.disabled=true;$('console').innerText='正在连接…'
 try{$('console').innerText=await api('ssh',{host,port,command,terminal:a==='terminal'})}finally{el.disabled=false}
 }
 if(a==='back'){$('msg').value+='\n'+$('console').innerText;dialog.close();$('msg').focus()}
 if(a)sync()
})
poll()
$('pickImage').onclick=async()=>{await api('picture');await sync()}
$('modelPicker').onclick=async()=>{
 if(busy&&!liveSwitch)return note('当前服务仍是旧版，下次启动工作台后可在运行中切换')
 const task=id, liveChoice=busy||!!t.goalRun, selection={mode:!liveChoice&&projectScope!=='none'?'team':mode,gpt:t.gptModel||'',gptEffort:t.gptEffort||'auto',ds:t.dsModel||'deepseek-flash',dsEffort:t.dsEffort||'auto',local:t.localModel||'',extModel:t.extModel||''}
 modal('切换模型','<p>正在读取模型目录…</p>')
 const fields=()=>{for(const name of ['mode','gpt','gptEffort','ds','dsEffort','local','extModel']){const el=$('pick-'+name);if(el)selection[name]=el.value}}
 function draw(catalog){
  if(!dialog.open||id!==task)return
  const field=(name,label,values)=>'<label class="modelField"><span>'+label+'</span><select id="pick-'+name+'">'+Object.entries(values).map(([value,nameText])=>'<option value="'+esc(value)+'">'+esc(nameText)+'</option>').join('')+'</select></label>'
  const modes={auto:'自动（先评估）',gpt:'仅 GPT',ds:'仅 DeepSeek',team:'GPT 与 DS 分工',external:'外部 API 模型'}
  if(!liveChoice&&catalog.allowed&&Object.keys(catalog.local).length)modes.local='仅本机模型'
  const gpts={'':'使用 Codex 默认模型',...catalog.gpt}
  if(selection.gpt&&!gpts[selection.gpt])gpts[selection.gpt]=selection.gpt+'（上次选择）'
  const effortOrder=['low','medium','high','xhigh','max','ultra','persistent']
  const gptEffortOptions=(model)=>{
   let supported=(catalog.gptEfforts&&catalog.gptEfforts[model||''])||null
   if(!supported){const all=[];for(const list of Object.values(catalog.gptEfforts||{}))for(const x of list)if(!all.includes(x))all.push(x);supported=all.length?all:effortOrder}
   supported=effortOrder.filter(x=>supported.includes(x))
   const out={auto:'自动（按需求判断）'}
   for(const x of supported)out[x]=GPT_EFFORT_NAMES[x]||x
   return out
  }
  const dsEffortOptions=()=>{const out={auto:'自动（按需求判断）'};for(const x of (catalog.dsEfforts||['off','low','high','max']))out[x]=DS_EFFORT_NAMES[x]||x;return out}
  const extOpts={'':'未选择外部模型'};for(const x of (catalog.external||[]))extOpts[x.id]=x.label;if(selection.extModel&&!extOpts[selection.extModel])extOpts[selection.extModel]=selection.extModel+'（已保存）'
  $('modal').innerHTML=field('mode',liveChoice?'后续调用':'下一条消息',modes)+field('gpt','GPT 模型（龙妈）',gpts)+field('gptEffort','GPT 思考深度（龙妈）',gptEffortOptions(selection.gpt))+field('ds','DS 模型（肥鱼）',catalog.ds)+field('dsEffort','DS 思考深度（肥鱼）',dsEffortOptions())+field('extModel','外部模型（Gemini / Claude / Qwen 等）',extOpts)+'<p class="muted">自动：未手动选深度且消息未明确要求时，按任务复杂度与当前环节判断；手动设置优先，并沿用至后续调用。可在消息里写“DS 用高思考 / GPT 用低思考”。</p>'+
   (modes.local?field('local','本机模型',catalog.local):'')+'<div class="modelAccess"><div class="row"><b>本机模型调用权限</b><span class="chip">'+(catalog.allowed?'已授权':'待授权')+'</span></div><p class="muted">'+(catalog.allowed?'发现 '+Object.keys(catalog.local).length+' 个本机模型。兼容 OpenAI 的本地服务可按端口添加。':'确认后可发现并调用本机推理服务及已支持的离线模型。')+'</p><div class="row"><button id="grantAccess">'+(catalog.allowed?'撤销本机模型授权':'完全授权 · 调用本机模型')+'</button>'+(catalog.allowed?'<div><input id="modelPort" placeholder="可选端口" inputmode="numeric"><button id="scanModels">重新发现</button></div>':'')+'</div></div><div class="row"><small class="muted">'+(liveChoice?'当前请求继续执行，下次调用生效':'按任务保存，从下一条消息生效')+'</small><button class="primary" id="saveModels">应用选择</button></div><div id="warning">'+esc(catalog.error)+'</div>'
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
  }
  $('pick-gpt').onchange=()=>{
   fields()
   const opts=gptEffortOptions(selection.gpt),el=$('pick-gptEffort'),current=selection.gptEffort
   el.innerHTML=Object.entries(opts).map(([value,nameText])=>'<option value="'+esc(value)+'">'+esc(nameText)+'</option>').join('')
   el.value=opts[current]?current:'auto';selection.gptEffort=el.value
  }
  $('pick-mode').disabled=!liveChoice&&projectScope!=='none'
  $('pick-mode').onchange=update;update()
  $('grantAccess').onclick=async e=>{
   fields()
   if(!catalog.allowed&&!confirm('授权 Tolunce-1.1 发现并调用本机模型？此权限仅用于推理，项目文件仍按每次写入授权处理。'))return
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
 modal('项目与权限','<div class="projectSheet"><div class="row"><strong>项目目录</strong><button id="browseRoot" class="block">'+ico('folder')+'浏览文件夹</button></div><div id="chosenRoot"></div><div id="recentRoots"></div><fieldset id="scopeOptions"><legend>项目访问权限</legend></fieldset><p class="muted">DS 接收相关路径和代码摘录。GPT 接收需求、检索引用或完整补丁，以及本地检查结果。</p><div class="row"><small class="muted">完全访问持续生效，单次检索或写入后回到手动模式</small><button id="confirmRoot" class="primary">保存权限</button></div></div>')
 const choices=[['full','完全访问 · 持续生效','自动或协作模式下，直接说项目名即可定位。查询自动读取，修改请求经 GPT 审查后写入。'],['none','仅对话','保留目录关联，本轮使用聊天框中的材料。'],['read','仅检索','DS 定位相关文件，返回带行号的引用，GPT 审查结论。'],['write','审查通过后写入','DS 编码并打包，GPT 审查通过后应用修改并保留备份。']]
 function update(){
  $('chosenRoot').innerText=folder||'请选择一个项目文件夹'
  $('confirmRoot').disabled=!['none','full'].includes(scope)&&!folder
  $('recentRoots').innerHTML=recent.length?'<small>最近项目</small> '+recent.map((path,i)=>'<button data-root-index="'+i+'" title="'+esc(path)+'">'+esc(path.split(/[\\/]/).pop())+'</button>').join(''):''
  $('scopeOptions').innerHTML='<legend>项目访问权限</legend>'+choices.map(([value,label,info])=>'<label class="scopeCard"><input type="radio" name="projectAccess" value="'+value+'" '+(scope===value?'checked':'')+'><span><b>'+label+'</b><small>'+info+'</small></span></label>').join('')
 }
 $('scopeOptions').onchange=e=>{scope=e.target.value;update()}
 $('recentRoots').onclick=e=>{const btn=e.target.closest('[data-root-index]');if(btn){folder=recent[Number(btn.dataset.rootIndex)];update()}}
 $('browseRoot').onclick=async e=>{
  const btn=e.currentTarget;btn.disabled=true
  try{const result=await api('browseProject',{id:task});if(result&&dialog.open){folder=result;update()}}finally{btn.disabled=false}
 }
 $('confirmRoot').onclick=async()=>{await api('setProject',{id:task,path:folder,access:scope});authorizedRoot=folder;projectScope=scope==='full'?'none':scope;dialog.close();await sync();$('msg').focus()}
 update()
}

// ---- Tiered sub-agent workflows (REA: Langflow nodes/edges + ClawsGO chat-first agent UX) ----
const WF_KIND_LABEL={agent:'子智能体',gate:'复核闸门',end:'结束'}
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
 if(!n)return '<div class="wfInspector"><p class="muted">点选画布节点，编辑它的名称、角色、指令和连线。</p></div>'
 let h='<div class="wfInspector"><div class="row"><b>节点配置</b><span class="chip">'+esc(WF_KIND_LABEL[n.type]||n.type)+'</span></div>'
 h+='<label>标题<input data-wf-field="title" value="'+esc(n.title||n.id)+'"></label>'
 if(n.type==='agent'){
  h+='<label>模型角色<select data-wf-field="role"><option value="GPT"'+(n.role==='GPT'?' selected':'')+'>GPT · 龙妈</option><option value="DS"'+(n.role==='DS'?' selected':'')+'>DS · 肥鱼</option></select></label>'
  h+='<label>思考强度<select data-wf-field="effort">'+wfEffortOptions(n.role||'DS',n.effort||'auto')+'</select></label>'
  h+='<label>子智能体指令<textarea rows="8" data-wf-field="prompt">'+esc(n.prompt||'')+'</textarea></label>'
  h+='<small class="muted">可用变量：{{input}} 用户任务、{{previous}} 上一节点输出、{{round}} 当前轮次。引擎也会附上任务和上游输出。</small>'
 }else if(n.type==='gate'){
  h+='<p class="muted">本地闸门：读取紧邻上游节点的最后一行 <b>[PASS]</b> 或 <b>[REVISE]</b>，再按连线上的「通过 / 需修改」条件选择下一节点。</p>'
 }else{
  h+='<p class="muted">结束节点：走到这里工作流正常完成；也可以不连结束节点，由没有出边的节点自然结束。</p>'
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
 const list=wfList.map(w=>'<button class="wfItem '+(w.id===wfDraft.id?'sel ':'')+(w.tier==='simple'?'simple':'advanced')+'" data-a="wfPick" data-v="'+esc(w.id)+'"><b>'+esc(w.name||'未命名')+'</b><small>'+esc(w.tier==='simple'?'① 语言描述':'② 高级画布')+' · '+(w.nodes||[]).length+' 个节点</small></button>').join('')
 let main=''
 if(wfTab==='natural'){
  main='<div class="wfNaturalPane"><label class="muted">用一两句话描述你的子智能体团队如何协作。GPT 会把它翻译成 Langflow 式的节点、角色指令、闸门与连线。</label>'+
   '<textarea id="wfNatural" rows="10" placeholder="例：GPT 先拆解任务和验收标准，交给 DS 执行，再由 GPT 独立复核。复核最后一行写 [PASS] 或 [REVISE]；需修改就回到 DS 重做，最多 3 轮。">'+esc(wfNatural||'')+'</textarea>'+
   '<div class="row"><button class="primary" data-a="wfCompose" '+(wfBusy?'disabled':'')+'>'+(wfBusy?'✎ 正在生成…':'✦ 让 GPT 生成配置')+'</button><span class="muted">生成后可切到「② 高级画布」逐项改。</span></div>'+
   '<div class="wfTips"><b>这一档适合</b><p>只想说清楚要谁做什么、什么时候重做或结束，不手画节点。示例：先用 GPT 制定计划，DS 执行；GPT 审稿，若不通过让 DS 修订，最多三轮。</p></div></div>'
 }else{
  const nodes=wfDraft.nodes.map(n=>'<div class="wfNode '+n.type+(n.id===wfSel?' sel':'')+'" data-wf-node="'+esc(n.id)+'" title="拖动改位置，点击选中" style="left:'+Number(n.x||0)+'px;top:'+Number(n.y||0)+'px"><span class="wfKind">'+esc(WF_KIND_LABEL[n.type]||n.type)+'</span><b>'+esc(n.title||n.id)+'</b><small>'+esc(n.type==='agent'?((n.role||'DS')+' · '+(n.effort||'auto')):(n.type==='gate'?'PASS / REVISE':'流程终点'))+'</small></div>').join('')
  const edgeList=wfDraft.edges.length?wfDraft.edges.map((e,i)=>'<span class="wfEdgeChip">'+esc(wfNodeName(e.from))+' → '+esc(wfNodeName(e.to))+'<select data-wf-edge="'+i+'" title="连线条件"><option value="always"'+(e.when==='always'?' selected':'')+'>总是</option><option value="pass"'+(e.when==='pass'?' selected':'')+'>PASS</option><option value="fail"'+(e.when==='fail'?' selected':'')+'>需修改</option></select><button data-a="wfDelEdge" data-v="'+i+'" title="删除连线">×</button></span>').join(''):'<span class="muted">还没有连线：在右侧选目标节点后「添加连线」。</span>'
  main='<div class="wfMetaRow"><label>名称<input id="wfName" data-wf-meta="name" value="'+esc(wfDraft.name||'')+'"></label><label class="grow">说明<input data-wf-meta="description" value="'+esc(wfDraft.description||'')+'"></label></div>'+
   '<div class="wfEdit"><div class="wfCanvasWrap"><div class="wfCanvas" id="wfCanvas" style="width:760px;height:370px"><svg id="wfEdges" width="760" height="370" aria-hidden="true">'+wfEdgeMarkup()+'</svg>'+nodes+'</div><small class="muted">拖动节点改布局 · 点击节点选中 · SVG 连线随拖拽实时更新</small></div>'+wfInspectorHTML()+'</div>'+
   '<div class="wfSettingsRow"><label>最大复核轮次<input type="number" min="1" max="8" data-wf-meta="max_rounds" value="'+esc(wfDraft.max_rounds||3)+'"></label><label>最多执行节点数<input type="number" min="1" max="40" data-wf-meta="max_steps" value="'+esc(wfDraft.max_steps||16)+'"></label><span class="wfEdgeList">'+edgeList+'</span></div>'+
   '<div class="row"><button data-a="wfAddAgent">＋ 子智能体</button><button data-a="wfAddGate">＋ 闸门</button><button data-a="wfAddEnd">＋ 结束</button><span class="grow"></span><button class="primary" data-a="wfSave" '+(wfBusy?'disabled':'')+'>保存</button></div>'
 }
 $('modal').innerHTML='<div class="wfWrap"><div class="wfSide"><div class="row"><b>我的工作流</b><button data-a="wfNew">＋ 新建</button></div><div class="wfList">'+(list||'<span class="muted">还没有保存的工作流</span>')+'</div><p class="muted">① 一句自然语言，让 GPT 生成配置；② 高级画布，像 Langflow 一样自己接节点。</p></div><div class="wfMain"><div class="wfHead"><div class="wfTabbar"><button data-a="wfTab" data-v="natural" class="'+(wfTab==='natural'?'selected':'')+'">① 语言描述</button><button data-a="wfTab" data-v="advanced" class="'+(wfTab==='advanced'?'selected':'')+'">② 高级画布</button></div><span class="grow"></span>'+(wfDraft.id?'<button data-a="wfDelete" title="删除此工作流">删除</button>':'')+'<button class="primary" data-a="wfUse" '+(wfBusy?'disabled':'')+'>选用并在对话中运行</button></div><div class="wfNotice">'+esc(wfNotice||'')+'</div>'+main+'<div id="warning" style="color:#c45039"></div></div></div>'
 wireWfCanvas()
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
  wfBusy=false;wfNotice='已保存：'+wfDraft.name+'。可在本轮对话选用它。';paintWorkflow();return true
 }catch(e){wfBusy=false;wfNotice='保存失败：'+(e.message||e);paintWorkflow();return false}
}
async function wfAction(a,v,el){
 if(wfBusy&&['wfCompose','wfSave','wfUse','wfDelete'].includes(a))return
 if(a==='wfNew'){wfDraft=wfFresh();wfSel=null;wfTab='advanced';wfNatural='';wfNotice='新草稿：编辑后记得保存。';paintWorkflow();return}
 if(a==='wfPick'){const w=wfList.find(x=>x.id===v);if(!w)return;wfDraft=wfClone(w);wfSel=wfDraft.start||(wfDraft.nodes[0]||{}).id||null;wfTab=w.tier==='simple'?'natural':'advanced';wfNatural=w.description||'';wfNotice='';paintWorkflow();return}
 if(a==='wfTab'){wfTab=v==='natural'?'natural':'advanced';if(wfTab==='advanced'&&!wfSel)wfSel=wfDraft.start||(wfDraft.nodes[0]||{}).id;wfNotice='';paintWorkflow();return}
 if(a==='wfCompose'){
  const text=($('wfNatural')?.value||'').trim();if(!text)return note('请先用一两句话描述想要的流程')
  wfNatural=text;wfBusy=true;wfNotice='GPT 正在把自然语言编译成节点、角色指令和连线，请稍候…';paintWorkflow()
  try{
   const r=await api('workflowCompose',{text});wfDraft=wfClone(r.workflow);wfSel=wfDraft.start;wfTab='advanced';wfBusy=false
   wfNotice=(r.warning?'⚠ '+r.warning+'。':'')+'GPT 已生成流程草稿：检查后点击「保存」或「选用并在对话中运行」。';paintWorkflow()
  }catch(e){wfBusy=false;wfNotice='生成失败：'+(e.message||e);paintWorkflow()}
  return
 }
 if(a==='wfSave'){await wfSaveCurrent();return}
 if(a==='wfUse'){
  if(!(await wfSaveCurrent()))return
  pendingWorkflow={id:wfDraft.id,name:wfDraft.name};wfNotice=''
  dialog.classList.remove('wfDialog');dialog.close();await sync();note('已选择工作流：'+wfDraft.name+'。在对话框输入目标后发送。');$('msg').focus();return
 }
 if(a==='wfDelete'){
  if(!wfDraft.id||!confirm('删除这个工作流？不会删除已有的对话记录。'))return
  try{await api('workflowDelete',{workflowId:wfDraft.id});wfList=await api('workflows');wfDraft=wfList.length?wfClone(wfList[0]):wfFresh();wfSel=wfDraft.start||null;wfTab=wfDraft.tier==='simple'?'natural':'advanced';wfNatural=wfDraft.description||'';wfNotice='已删除';paintWorkflow()}catch(e){wfNotice='删除失败：'+(e.message||e);paintWorkflow()}
  return
 }
 if(a==='wfAddAgent'){const id=wfNextId('n');wfDraft.nodes.push({id,type:'agent',title:'子智能体 '+id,role:'DS',effort:'auto',prompt:'你是子智能体。根据上游输入和用户任务完成分配给你的工作；不确定时说明缺口，不编造事实。',x:20+((wfDraft.nodes.length%3)*230),y:40+(Math.floor(wfDraft.nodes.length/3)*140)});wfSel=id;wfNotice='';paintWorkflow();return}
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
api('workflows').then(v=>{wfList=v;let c=$('workflowCount');if(c)c.innerText=v.length}).catch(()=>{})

// ---- Local full-permission toolbox (built on the ClawsGO host-tool model) ----
function paintToolbox(){
 if(!toolInfo)return
 const tools=toolInfo.tools||[]
 if(!toolSel||!tools.some(t=>t.name===toolSel))toolSel=(tools[0]||{}).name||''
 const sel=tools.find(t=>t.name===toolSel)
 const list=tools.map(t=>'<button class="tbItem '+(t.name===toolSel?'sel':'')+'" data-a="tbPick" data-v="'+esc(t.name)+'"><b>'+esc(t.title)+'</b><small>'+esc(t.name)+' · '+esc(t.category)+'</small></button>').join('')
 const all=[...(toolInfo.runtimes||[]),...(toolInfo.installed||[])].filter(r=>r.exists)
 const runs=all.map(r=>'<span class="tbRun" title="'+esc(r.path||'')+'">'+esc(r.name)+(r.version?' · '+esc(String(r.version).split(' ')[0]):'')+'</span>').join('')
 let detail='<p class="muted">选择左侧工具查看说明并手动试运行。</p>'
 if(sel){
  detail='<div class="tbDetailHead"><div><b>'+esc(sel.title)+'</b> <code>'+esc(sel.name)+'</code></div><span class="tbAccess">完全权限</span></div>'+
   '<p>'+esc(sel.description)+'</p><div class="tbHint">参数：'+esc(sel.args_help||'无')+'（JSON 对象）</div>'+
   '<textarea id="tbArgs" rows="7" spellcheck="false" placeholder="{\\"path\\":\\"...\\"}">'+esc(toolArgs)+'</textarea>'+
   '<div class="row"><button class="primary" data-a="tbRun" '+(toolBusy?'disabled':'')+'>'+(toolBusy?'运行中…':'运行工具')+'</button><span class="muted">GPT / DS / 工作流子智能体会自动调用这些工具</span></div>'+
   (toolResult?'<pre class="tbResult">'+esc(toolResult)+'</pre>':'')
 }
 $('modal').innerHTML='<div class="tbWrap"><div class="tbBanner"><b>本地工具箱 · 完全权限</b><span>不经过云端 · 以当前 Windows 用户身份直接执行 · 每次调用自动记入对话框日志</span></div><div class="tbRuntimes">'+runs+'</div><div class="tbGrid"><div class="tbList">'+list+'</div><div class="tbDetail">'+detail+'</div></div><div id="warning" style="color:#c45039"></div></div>'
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
