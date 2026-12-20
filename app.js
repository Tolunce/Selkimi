'use strict'
const $=s=>document.getElementById(s),esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const EFFORT_LABEL={off:'Off',low:'Low',medium:'Medium',high:'High',xhigh:'xhigh',max:'Max',ultra:'Ultra',persistent:'Persistent'}
const key=location.hash.slice(1)||sessionStorage.keyDesk
sessionStorage.keyDesk=key
history.replaceState(null,'','/')
let reload
try{reload=JSON.parse(sessionStorage.getItem('Selkimi-reload-draft')||sessionStorage.getItem('tolunce-reload-draft')||'null')}catch{}
const editor=$('msg'),dialog=$('dialog'),scrollBox=$('scroll'),drafts=new Map(Object.entries(reload?.draft||{})),sending=new Set()
let id=reload?.id||sessionStorage.activeGroup||'', t, data, seq=0, timer, toastTimer, composing=false, lastFeed='', oldRevision=''
async function api(op,o={}){
 const r=await fetch('/api',{method:'POST',headers:{'X-Desk':key,'Content-Type':'application/json'},body:JSON.stringify({op,id,...o})})
 if(r.status===403)throw Error('请从桌面快捷方式重新打开')
 const j=await r.json();if(j.error)throw Error(j.error)
 return j.result
}
function note(msg){
 if(dialog.open){$('warning').textContent=msg;return}
 clearTimeout(toastTimer);$('toast').textContent=msg;$('toast').hidden=false
 toastTimer=setTimeout(()=>$('toast').hidden=true,4400)
}
function error(e){if(dialog.open)$('warning').textContent=e.message||e;else note(e.message||String(e))}
function modal(title,html){
 dismiss();dialog.classList.remove('wfDialog');$('close').disabled=false;$('head').textContent=title;$('warning').textContent=''
 $('toast').hidden=true;$('modal').innerHTML=html;if(!dialog.open)dialog.showModal();$('modal').scrollTop=0
}
$('close').onclick=()=>dialog.close()
dialog.onclose=()=>editor.focus()
dialog.oncancel=e=>{if(dialog.classList.contains('wfDialog')&&wfBusy)e.preventDefault()}
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-a]')
 if(b?.dataset.a==='lhInfo')api('longHorizonInfo',{run:b.dataset.v}).then(openLhArchive).catch(error)
 if(b?.dataset.a==='lhOpen')api('longHorizonOpen',{run:b.dataset.v}).catch(error)
 if(b?.dataset.a.startsWith('wf'))wfAction(b.dataset.a,b.dataset.v,b).catch(error)
})
function brief(text){
 const lines=text.split(/\n/).map(x=>x.replace(/^[#>*\s-]+/,'').replace(/[*_]/g,'').trim()).filter(x=>x.length>1&&!/^(\[PASS\]|\[REVISE\]|[{}]|~~~|```)/.test(x))
 const line=(lines.find(x=>/^(已|完成|结论|结果|本次|发现|未能|修复|检查)/.test(x))||lines[0]||'展开查看完整内容').split(/[。！？]/)[0]
 return line.slice(0,82)+(line.length>82?'…':'')
}
function toolBrief(text){
 const cmd=text.match(/"command"\s*:\s*"([^"]+)/i)?.[1]||text
 const action=/Get-ChildItem|fs_list|dir\s+\/s/i.test(cmd)?'请求列出目录并筛选文件':/fs_search|Select-String/i.test(cmd)?'请求搜索项目内容':/Get-Content|fs_read/i.test(cmd)?'请求读取文件':/fs_edit|fs_create/i.test(cmd)?'请求修改文件':'工具请求'
 return action+'，这条记录没有执行回执'
}
function fold(k,label,text,desc,state=''){
 const size=text.length>=1000?(text.length/1000).toFixed(1)+' 千字':text.length+' 字'
 return '<div class="fold '+state+'"><details data-key="'+k+'"><summary><b>'+esc(label)+'</b><small>'+size+'</small><span></span></summary><div class="payload"><pre>'+esc(text)+'</pre><button class="copy">复制原文</button></div></details><p>'+esc(desc)+'</p></div>'
}
function eventView(e,i){
 const edit=e.type==='edit'
 const raw=e.raw||e.diff||(e.lines||[]).join('\n')||e.summary||''
 const state={applied:'已写入',pending:'待复核',discarded:'已丢弃',superseded:'已替换',error:'未完成',running:'进行中',warn:'注意',ok:'完成'}[e.status]||''
 const desc=edit?state+' · '+e.path+'　新增 '+e.added+' 行，删除 '+e.removed+' 行':e.summary||brief(raw)
 return fold('e'+i,(e.title||'操作记录')+' · '+state,raw,desc,e.status==='error'?'warn':'')
}
// Message text is never interpreted as HTML. Render a small, escaped Markdown subset.
function richText(raw){
 const inline=s=>esc(s).replace(/`([^`\n]+)`/g,'<code>$1</code>').replace(/\*\*([^*\n]+)\*\*/g,'<strong>$1</strong>')
 const chunks=raw.split(/^```[^\n]*\n?/gm)
 return chunks.map((s,i)=>{
  if(i%2)return '<pre>'+esc(s)+'</pre>'
  return s.replace(/\n$/,'').split('\n').map(line=>{
   if(/^#{1,6} /.test(line))return '<b class="heading">'+inline(line.replace(/^#+ +/,''))+'</b>'
   if(/^\s*[-*] /.test(line))return '<div class="bullet">'+inline(line.replace(/^\s*[-*] /,''))+'</div>'
   if(/^\[(PASS|REVISE)\]$/.test(line))return '<b class="verdict">'+(line==='[PASS]'?'已通过':'需修改')+'</b>'
   return '<div>'+inline(line||'\u00a0')+'</div>'
  }).join('')
 }).join('')
}
function messageView(m,i){
 const text=m.text||'', who=m.who||'成员', mine=who==='我'
 const tool=/<<\s*TOOL_CALL|<tool_call>|[|｜]DSML/i.test(text)
 const time=m.at?new Date(1000*m.at).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'}):''
 const meta=[m.persona?.replace(/^[①-⑳] (GPT|DS) /,''),m.model!==who?m.model:'',m.effort,m.steer?'补充 · '+m.delivery:'',m.superseded?'已中断':m.partial?(t.running?'处理中':'未完成'):'',time].filter(Boolean)
 const folded=tool||m.superseded
 const content=folded?fold('m'+i,tool?'工具请求':'已中断的回复',text,tool?toolBrief(text):brief(text)):
   '<div class="prose">'+(mine?esc(text):richText(text||(m.partial?'正在处理…':'')))+'</div>'
 return '<article class="'+(mine?'mine':'')+'"><div class="by">'+(mine?'':badge(who))+'<b>'+esc(modelName(who))+'</b><small>'+esc(meta.join(' · '))+'</small>'+
 '<button class="icon copy" data-copy="'+i+'" title="复制消息" aria-label="复制消息">'+icon('copy')+'</button></div>'+content+'</article>'
}
function feed(){
 const sig=JSON.stringify([id,activity,t.running,t.status,t.messages,t.events,t.contextStart,t.error])
 if(lastFeed===sig)return
 const box=$('feed'), changed=box.dataset.id!==id
 const end=changed||scrollBox.scrollHeight-scrollBox.scrollTop-scrollBox.clientHeight<90
 const opened=new Map(changed?[]:[...box.querySelectorAll('details[open]')].map(el=>[el.dataset.key,el.querySelector('pre').scrollTop]))
 const list=activity?t.events.map((e,i)=>[e.at,eventView(e,i)]):t.messages.map((m,i)=>[m.at,messageView(m,i)])
 if(!activity){
  t.events.forEach((e,i)=>{if(e.type==='edit'||e.status==='error'||e.status==='warn')list.push([e.at,eventView(e,i)])})
  if(t.contextStart)list.push([(t.messages[t.contextStart]?.at||Date.now()/1000)-.001,'<div class="boundary">上方消息仅留档，群成员不会收到</div>'])
 }
 box.innerHTML=(activity?'<h2>运行记录</h2>':'')+list.sort((a,b)=>a[0]-b[0]).map(x=>x[1]).join('')
 if(activity&&!list.length)box.insertAdjacentHTML('beforeend','<p class="muted">还没有运行记录。群成员的工具调用和文件改动会显示在这里。</p>')
 if(t.error&&!t.running)box.insertAdjacentHTML('beforeend','<p class="error">'+esc(t.error)+'</p>')
 if(t.running&&!activity&&!t.messages.some(m=>m.partial))box.insertAdjacentHTML('beforeend','<div class="working"><i class="signal"></i>'+esc(t.status)+'</div>')
 box.dataset.id=id; lastFeed=sig
 for(const el of box.querySelectorAll('details'))if(opened.has(el.dataset.key)){el.open=true;el.querySelector('pre').scrollTop=opened.get(el.dataset.key)}
 if(end)scrollBox.scrollTop=scrollBox.scrollHeight
}
function setHTML(el,s){if(el.cache!==s){el.innerHTML=s;el.cache=s}}

// Room navigation and keyboard actions
const shell=document.body, inspector=document.querySelector('aside')
const compact=matchMedia('(max-width: 780px)')
const overlay=matchMedia('(max-width: 1120px)')
let activity=false
function panes(){
 const navOpen=compact.matches?shell.classList.contains('mobileNav'):!shell.classList.contains('collapsed')
 $('veil').hidden=!(compact.matches&&navOpen||overlay.matches&&!inspector.hidden)
 $('info').setAttribute('aria-expanded',String(!inspector.hidden))
}
function showInfo(show){
 shell.classList.remove('mobileNav')
 inspector.hidden=!show
 panes()
}
$('info').onclick=()=>showInfo(inspector.hidden)
$('hide').onclick=()=>showInfo(false)
$('collapse').onclick=()=>{shell.classList.remove('mobileNav');if(!compact.matches)shell.classList.add('collapsed');panes()}
$('expand').onclick=()=>{showInfo(false);shell.classList.remove('collapsed');if(compact.matches)shell.classList.add('mobileNav');panes()}
function dismiss(){
 shell.classList.remove('mobileNav')
 if(overlay.matches)showInfo(false)
 panes()
}
$('veil').onclick=dismiss
compact.onchange=dismiss
overlay.onchange=dismiss
$('keys').onclick=()=>modal('快捷键','<div class="shortcuts">'+[
 ['搜索群聊','Ctrl K'],['新建群聊','Ctrl I'],['发送消息或补充要求','Enter'],['换行','Shift Enter'],['关闭窗口或侧栏','Esc']
].map(([name,key])=>'<div class="row">'+name+'<kbd>'+key+'</kbd></div>').join('')+'</div>')
document.addEventListener('keydown',e=>{
 if(dialog.open||e.isComposing)return
 if(e.key==='Escape'){showInfo(false);if(activity)$('activity').click()}
 if(!(e.ctrlKey||e.metaKey)||e.altKey||e.shiftKey)return
 const btn={i:'new',k:'find'}[e.key.toLowerCase()]
 if(btn&&t){e.preventDefault();$(btn).click()}
})
function groupName(x){return x.title==='新任务'?'新群聊':x.title}
function roomList(items,dates=false){
 return items.map(x=>'<button class="room '+(x.id===id?'active':'')+'" data-id="'+esc(x.id)+'" title="'+esc(x.title)+'">'+
 icon('chat')+'<span>'+esc(groupName(x))+'</span>'+(dates?'<small>'+new Date(x.time*1000).toLocaleDateString('zh-CN')+'</small>':x.status==='进行中'?'<i class="signal"></i>':'')+'</button>').join('')
}
$('find').onclick=()=>{
 modal('搜索群聊','<input id="query" type="search" placeholder="输入群聊名称" aria-label="群聊名称"><div id="results"></div>')
 const q=$('query')
 q.oninput=()=>{
  const list=data.tasks.filter(x=>groupName(x).toLowerCase().includes(q.value.trim().toLowerCase()))
  $('results').innerHTML=roomList(list,true)||'<p class="muted">找不到相符的群聊</p>'
 }
 q.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)$('results').querySelector('button')?.click()}
 q.oninput();q.focus()
}
$('title').onclick=()=>{
 modal('修改群名','<form id="renameForm"><input id="rename" aria-label="群名" maxlength="70"><div class="saveRow"><button class="primary">保存</button></div></form>')
 $('rename').value=groupName(t);$('rename').select()
 $('renameForm').onsubmit=async e=>{
  e.preventDefault()
  const title=$('rename').value.trim()
  if(!title)return $('rename').focus()
  try{await api('rename',{title});dialog.close();await sync()}catch(e){error(e)}
 }
}
$('activity').onclick=()=>{
 if(!t)return
 activity=!activity;render()
 scrollBox.scrollTop=scrollBox.scrollHeight
}
function jumpState(){
 $('bottom').hidden=activity||scrollBox.scrollHeight-scrollBox.scrollTop-scrollBox.clientHeight<180
}
$('bottom').onclick=()=>scrollBox.scrollTop=scrollBox.scrollHeight
scrollBox.onscroll=jumpState

function modelName(role){
 return role==='DS'?'DeepSeek':data.models.find(m=>m.id===role)?.label||role
}
function roleLabel(n){
 return (n.title||'').replace(/^[①-⑳]\s*/,'').replace(/^(GPT|DS)\s+/,'').replace(/^[a-z-]+ · /,'')
}
function badge(x){
 const letter=x==='DS'?'D':x==='GPT'?'G':x.slice(0,1).toUpperCase()
 return '<i class="avatar '+(x==='DS'?'blue':x==='GPT'?'pine':'')+'">'+esc(letter)+'</i>'
}
function roster(members){
 return members.map(n=>'<div class="member">'+badge(n.role)+'<span><b>'+esc(modelName(n.role))+'</b><small>'+esc(roleLabel(n))+'</small></span></div>').join('')
}
function route(members){
 const list=members.slice(0,3)
 return '<button class="routeLine" data-do="flow" title="查看和调整工作流">'+
 '<span class="routeTitle">'+esc(t.groupFlow.name)+icon('down')+'</span><span class="chain">'+
 list.map(n=>'<span title="'+esc(modelName(n.role)+' · '+roleLabel(n))+'">'+badge(n.role)+'<em>'+esc(roleLabel(n))+'</em></span>').join(icon('arrow'))+
 (members.length>3?'<small>+'+(members.length-3)+'</small>':'')+'</span></button>'
}
function render(){
 const w=t.groupFlow,members=w.nodes.filter(x=>x.type==='agent')
 const home=!activity&&!t.messages.length&&!t.events.length&&!t.error&&!t.running
 shell.classList.toggle('home',home)
 shell.classList.toggle('busy',t.running)
 shell.classList.toggle('logs',activity)
 shell.classList.remove('offline')
 $('local').textContent='本地服务已连接'
 $('room').textContent=groupName(t)
 $('status').textContent=home?'':t.status
 $('status').title=t.error||''
 $('activity').setAttribute('aria-pressed',String(activity))
 $('activity').querySelector('span').textContent=activity?'返回对话':'运行记录'+(t.events.length?' · '+t.events.length:'')
 $('date').textContent=new Date().toLocaleDateString('zh-CN',{month:'long',day:'numeric',weekday:'long'}).replace('星期','　星期')
 $('greeting').textContent=groupName(t)==='新群聊'?'发起协作':groupName(t)
 $('pathLabel').textContent=t.project?t.project.split(/[\\/]/).pop()+' · '+(t.allowEdits?'可修改':'只读'):'选择项目'
 $('project').title=t.project||'选择项目'
 $('skillLabel').textContent='技能'+(t.skills.length?' · '+t.skills.length:'')
 $('flowLabel').textContent=w.name
 setHTML($('groups'),roomList(data.tasks))
 setHTML($('route'),route(members))
 const tasks=(t.assignments||[]).map(x=>'<div class="task"><small>'+esc(x.member+' · '+x.status)+'</small><div>'+esc(x.task)+'</div><small>验收 · '+esc(x.accept)+'</small></div>').join('')
 const settings=(tasks?'<h4>任务分工</h4>'+tasks:'')+longHorizonHTML(t)+
 '<h4>工作流<button data-do="flow">编辑</button></h4><b>'+esc(w.name)+'</b>'+roster(members)+
 '<h4>项目<button data-do="project">设置</button></h4><div class="path">'+esc(t.project||'尚未选择项目')+'</div>'+
 (t.legacyProject?'<p>旧项目需要重新选择</p>':'')+
 '<h4>共享技能<button data-do="skills">管理</button></h4><p>'+esc(t.allSkills?'全库可用 · '+data.skillCount+' 项':'仅已选的 '+t.skills.length+' 项')+'</p>'+
 [...t.skillNames,...(t.autoSkills||[]).map(x=>'匹配 · '+x.name)].map(x=>'<span class="chip">'+esc(x)+'</span>').join('')
 setHTML($('settings'),settings)
 editor.maxLength=t.running?20000:40000
 $('send').title=t.running?'发送补充要求':'发送'
 $('send').setAttribute('aria-label',$('send').title)
 $('stop').hidden=!t.running
 $('hint').textContent=t.running?'补充将更新当前步骤':'Shift + Enter 换行'
 editor.placeholder=t.running?'补充要求，或纠正当前方向…':home?'描述任务，或粘贴要处理的内容…':'发消息给全群…'
 feed()
 jumpState()
}

async function sync(){
 clearTimeout(timer)
 const s=++seq
 try{
  const x=await api('state')
  if(s!==seq)return
  if(!x.groupVersion)throw Error('正在切换协作服务…')
  if(oldRevision&&x.uiRevision!==oldRevision&&!dialog.open&&sending.size===0){
   location.reload();return
  }
  oldRevision=x.uiRevision;data=x
  const change=t?.id!==x.current.id
  t=x.current;id=t.id;sessionStorage.activeGroup=id
  if(change){
   editor.value=(reload?.id===id?reload.msg:drafts.get(id))??''
   reload=null;activity=false;sessionStorage.removeItem('Selkimi-reload-draft');sessionStorage.removeItem('tolunce-reload-draft');resize();editor.focus()
  }
  render()
 }catch(e){shell.classList.add('offline');$('local').textContent='服务未连接';$('status').textContent=e.message;console.error(e)}
 finally{if(s===seq)timer=setTimeout(sync,t?.running?620:2200)}
}
// Each group owns its draft. Restore the right one after a page refresh too.
window.addEventListener('pagehide',()=>{
 if(t)sessionStorage.setItem('Selkimi-reload-draft',JSON.stringify({id:t.id,msg:editor.value,draft:Object.fromEntries(drafts)}))
})
function resize(){editor.style.height='auto';editor.style.height=Math.min(205,Math.max(66,editor.scrollHeight))+'px';drafts.set(id,editor.value)}
editor.oninput=resize
editor.oncompositionstart=()=>composing=true
editor.oncompositionend=()=>composing=false
editor.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing&&!composing&&e.keyCode!==229&&!e.shiftKey){e.preventDefault();if(!e.repeat)send()}}
async function send(){
 if(!t||t.id!==id||composing||sending.has(id))return
 const text=editor.value,g=id
 if(!text.trim())return editor.focus()
 activity=false;sending.add(g);editor.value='';resize();editor.focus()
 try{
  await api(t.running?'steer':'send',{id:g,text,turn:t.turn,groupVersion:2})
  if(id===g){scrollBox.scrollTop=scrollBox.scrollHeight;await sync()}
 }catch(e){
  const restored=text+((drafts.get(g)||'')?'\n'+drafts.get(g):'')
  drafts.set(g,restored)
  if(g===id){editor.value=restored;resize()}
  error(e);await sync()
 }finally{sending.delete(g)}
}
$('send').onmousedown=e=>e.preventDefault()
$('send').onclick=send
$('stop').onclick=()=>api('stop',{turn:t.turn}).then(sync).catch(error)
$('new').onclick=async()=>{
 if($('new').disabled)return
 $('new').disabled=true
 try{dismiss();id=await api('new');await sync()}catch(e){error(e)}
 finally{$('new').disabled=false}
}
const LH_STATUS={running:'运行中',completed:'已完成',paused:'已暂停',needs_revision:'需修改',stopped:'已停止',error:'异常'}
const LH_LEDGER={verified:'通过',rejected:'未通过',paused:'暂停'}
function longHorizonHTML(x){
 const l=x.longHorizon
 if(!l||!l.runId)return ''
 const st=LH_STATUS[l.status]||l.status||''
 const stats=[['当前轮次',l.round||1],['上下文压缩',(l.compressionCycles||0)+' 次'],['验收记录',(l.ledgerEntries||0)+' 条'],['记忆命中',(l.memoryHits||0)+' 次'],['原始产出',(l.outputs||0)+' 份'],['请求长度',(l.lastRequestChars||0)+' 字']]
 const rows=stats.map(([label,v])=>'<div><dt>'+label+'</dt><dd>'+esc(v)+'</dd></div>').join('')
 const budget='交接包 '+esc(l.lastContextChars||0)+' / '+esc(l.contextBudget||0)+' 字符'
 return '<div class="proposal lhInfo"><b>长程上下文 · '+esc(st)+'</b><dl>'+rows+'</dl><p>'+budget+'</p><div class="row"><button data-a="lhInfo" data-v="'+esc(l.runId)+'">查看长程档案</button><button data-a="lhOpen" data-v="'+esc(l.runId)+'">打开档案目录</button></div></div>'
}
function openLhArchive(d){
 const s=d.summary||{},st=LH_STATUS[s.status]||s.status||''
 const ledger=(d.ledger||[]).slice(-40).map(row=>'<div class="lhLedgerRow"><span class="chip">R'+esc(row.round||0)+' · '+esc(LH_LEDGER[row.status]||row.status||'')+'</span> '+esc(row.summary||'')+' <small>'+esc(row.evidence||'')+'</small></div>').join('')||'<p class="muted">尚无验收记录</p>'
 const artifacts=(d.artifacts||[]).map(a=>'<li><code>'+esc(a.path)+'</code> <small>'+esc(a.node||'')+' · R'+esc(a.round||'')+' · +'+esc(a.added||0)+'/-'+esc(a.removed||0)+'</small></li>').join('')||'<li class="muted">尚无本机工具记录的改动文件</li>'
 const workers=(d.workers||[]).slice().reverse().map(w=>'<li><code>'+esc(w.file)+'</code> <small>R'+esc(w.round||0)+' · '+esc(w.node||'')+' · '+esc(w.role||'')+' · '+esc(w.chars||0)+' 字符 · '+(w.receiptValid?'有交接回执':'无结构化回执')+'</small></li>').join('')||'<li class="muted">尚无产出</li>'
 const memory=(d.memory||[]).map(m=>'<li><span class="chip">'+esc(m.kind||'fact')+'</span> '+esc(m.text||'')+' <small>'+esc(m.evidence||m.runId||'')+'</small></li>').join('')||'<li class="muted">暂无有效长期记忆</li>'
 const html='<div class="lhArchive"><div class="lhStats"><span class="chip">'+esc(st)+'</span><span>第 '+esc(s.round||1)+' 轮</span><span>压缩 '+esc(s.compressionCycles||0)+' 次</span><span>待压缩 '+esc(s.pendingChars||0)+' 字符</span><span>账本 '+esc(s.ledgerEntries||0)+' 条</span><span>上下文 '+esc(s.lastContextChars||0)+' / '+esc(s.contextBudget||0)+' 字符</span><button data-a="lhOpen" data-v="'+esc(d.runId||'')+'">打开档案目录</button></div>'+
 '<details open><summary>交接摘要 · handoff.md</summary><div class="prose">'+richText(d.handoff||'')+'</div></details>'+
 '<details><summary>任务契约 · brief.md</summary><pre>'+esc(d.brief||'')+'</pre></details>'+
 '<details><summary>验收账本 · ledger.jsonl（'+esc((d.ledger||[]).length)+'）</summary>'+ledger+'</details>'+
 '<details><summary>本机改动索引 · artifacts.json（'+esc((d.artifacts||[]).length)+'）</summary><ul>'+artifacts+'</ul></details>'+
 '<details><summary>落盘产出 · workers/（'+esc((d.workers||[]).length)+'）</summary><ul>'+workers+'</ul></details>'+
 '<details><summary>有效的长期记忆（'+esc((d.memory||[]).length)+'）</summary><ul>'+memory+'</ul></details>'+
 '<p class="muted">档案目录：'+esc(d.dir||'')+'</p></div>'
 modal('长程档案 · '+d.runId,html)
}

async function projectDialog(){
 let path=t.project
 modal('项目与权限','<p>只允许读取所选项目里的文本文件。切换目录后，旧消息留在群里，不再发给成员。</p>'+
 (t.legacyProject?'<p>原目录 · '+esc(t.legacyProject)+'</p>':'')+
 '<div class="path" id="chosen"></div><div class="row"><button id="choose">选择文件夹</button><button id="unbind">解除绑定</button></div><label class="switch"><input type="checkbox" id="edit">允许修改 · 其他模型复核通过后写入并备份</label><div class="saveRow"><button class="primary" id="bind">确定</button></div>')
 function show(edit){$('chosen').textContent=path||'未选择项目';$('edit').checked=!!edit;$('edit').disabled=!path}
 show(t.allowEdits)
 $('choose').onclick=async()=>{try{let x=await api('choose');if(x&&$('chosen')){path=x;show(false)}}catch(e){error(e)}}
 $('unbind').onclick=()=>{path='';show(false)}
 $('bind').onclick=()=>api('project',{path,allowEdits:$('edit').checked,resume:!!(path&&t.legacyProject&&path.toLowerCase()===t.legacyProject.toLowerCase()&&confirm('将原群历史带入本项目？\n取消则从新上下文开始。'))}).then(()=>{dialog.close();sync()}).catch(error)
}
async function skills(){
 let records=await api('skills'), chosen=new Set(t.skills),limit=65
 modal('群技能库','<div class="row"><input class="grow" id="search" type="search" placeholder="搜索名称或用途"><button id="refresh">刷新</button><button id="import">导入 ZIP</button></div><label class="switch"><input type="checkbox" id="all">共享整个技能库，按需读取</label><p>勾选的技能会优先提供给全群。关闭全库共享后，仅勾选项可用。</p><div id="skillList"></div><div class="row saveRow"><span class="grow" id="count"></span><button class="primary" id="saveSkills">保存到群</button></div>')
 $('all').checked=t.allSkills
 function paint(){
  const q=$('search').value.toLowerCase()
  const rows=records.filter(x=>(x.name+' '+x.desc).toLowerCase().includes(q)).sort((a,b)=>Number(chosen.has(b.id))-Number(chosen.has(a.id)))
  $('skillList').innerHTML=rows.length===0?'<p>没有找到匹配的技能</p>':rows.slice(0,limit).map(x=>'<section><label><input type="checkbox" data-sid="'+esc(x.id)+'" '+(chosen.has(x.id)?'checked':'')+'>'+esc(x.name)+'</label> <small>'+esc(x.source)+'</small><details data-view="'+esc(x.id)+'"><summary>'+esc((x.desc||'查看说明').slice(0,125))+'</summary><pre></pre></details></section>').join('')+
 (limit<rows.length?'<button id="more">显示更多</button>':'')
  if($('more'))$('more').onclick=()=>{limit+=65;paint()}
  $('count').textContent='已选 '+chosen.size+' 项　找到 '+rows.length+' 项'
 }
 paint()
 $('skillList').onchange=e=>{const x=e.target;if(!x.dataset.sid)return;if(x.checked)chosen.add(x.dataset.sid);else chosen.delete(x.dataset.sid);$('count').textContent='已选 '+chosen.size+' 项'}
 $('skillList').addEventListener('toggle',async e=>{const x=e.target;if(!x.open||!x.dataset.view)return;try{x.querySelector('pre').textContent=await api('viewskill',{skill:x.dataset.view})}catch(e){error(e)}},true)
 $('search').oninput=()=>{limit=65;paint()};$('search').focus()
 $('refresh').onclick=async()=>{try{records=await api('skills',{refresh:true});paint()}catch(e){error(e)}}
 $('import').onclick=async()=>{try{const n=await api('import');if(n!==null){records=await api('skills');paint();$('count').textContent='已导入 '+n+' 项'}}catch(e){error(e)}}
 $('saveSkills').onclick=()=>api('select',{skills:[...chosen],allSkills:$('all').checked}).then(()=>{dialog.close();sync()}).catch(error)
}
$('library').onclick=$('skillQuick').onclick=()=>skills().catch(error)
$('project').onclick=projectDialog
$('apis').onclick=openApiModels
document.addEventListener('click',e=>{
 const b=e.target.closest('button')
 if(!b)return
 if(b.dataset.id){if(dialog.open)dialog.close();dismiss();activity=false;id=b.dataset.id;sync()}
 if(b.classList.contains('copy'))navigator.clipboard.writeText(b.dataset.copy!==undefined?t.messages[b.dataset.copy].text:b.previousElementSibling.textContent).then(()=>note('已复制')).catch(error)
 if(b.dataset.do==='skills')$('library').click()
 if(b.dataset.do==='project')projectDialog()
 if(b.dataset.do==='flow')openWorkflows()
})
function roleOptions(role){
 const choices=[{id:'GPT',label:'GPT'},{id:'DS',label:'DeepSeek'},...data.models]
 if(!choices.some(x=>x.id===role))choices.push({id:role,label:role+' · 未配置'})
 return choices.map(x=>'<option value="'+esc(x.id)+'" '+(role===x.id?'selected':'')+'>'+esc(x.label)+'</option>').join('')
}


async function openApiModels(){
 let data;try{data=await api('externalConfig')}catch(e){return note(e.message||String(e))}
 let html='<p class="muted">密钥保存在本机 DualDeskData/providers.json。保存后，在「工作流」中为成员选模型。入群后，该服务会收到任务、群上下文、相关技能和使用到的文件内容。</p>'
 for(const p of data.providers){
  const k='api-key-'+p.id,b='api-base-'+p.id,m='api-models-'+p.id,c='api-clear-'+p.id
  html+='<section class="apiProvider" data-api="'+esc(p.id)+'"><h4>'+esc(p.label)+'</h4>'+'<label class="modelField"><span>API Key</span><input id="'+k+'" type="password" autocomplete="off" placeholder="'+(p.hasKey?'已保存，留空不改':'输入 API Key')+'"></label>'+'<label class="modelField"><span>Base URL</span><input id="'+b+'" type="text" value="'+esc(p.baseUrl)+'" placeholder="'+esc(p.defaultBaseUrl)+'"></label>'+'<label class="modelField"><span>模型名称</span><textarea id="'+m+'" rows="2" placeholder="每行一个，或用逗号分隔">'+esc(p.modelsText)+'</textarea></label>'+(p.hasKey?'<label><input type="checkbox" id="'+c+'"> 清除已保存的密钥</label>':'')+'</section>'
 }
 html+='<div class="row saveRow"><button class="primary" id="saveApis">保存配置</button></div>'
 modal('模型服务','<div class="providerTabs">'+data.providers.map(p=>'<button data-provider="'+esc(p.id)+'">'+esc(p.label.split('（')[0])+'</button>').join('')+'</div>'+html)
 const tabs=[...document.querySelectorAll('[data-provider]')]
 for(const tab of tabs)tab.onclick=()=>{
  for(const btn of tabs)btn.setAttribute('aria-pressed',String(btn===tab))
  for(const panel of document.querySelectorAll('[data-api]'))panel.hidden=panel.dataset.api!==tab.dataset.provider
 }
 tabs[0]?.click()
 $('saveApis').onclick=async e=>{
  e.target.disabled=true
  try{
   const rows=[...document.querySelectorAll('.apiProvider')].map(sec=>{const id=sec.dataset.api;return {id,apiKey:sec.querySelector('input[type=password]').value,baseUrl:sec.querySelector('input[type=text]').value,modelsText:sec.querySelector('textarea').value,clearKey:!!sec.querySelector('input[type=checkbox]')?.checked}})
   await api('saveExternalConfig',{providers:rows});dialog.close();await sync();note('API 配置已保存')
  }catch(err){$('warning').textContent=err.message||String(err);e.target.disabled=false}
 }
}



sync()
