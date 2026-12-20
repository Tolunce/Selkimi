'use strict'
const $=s=>document.getElementById(s),esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const EFFORT_LABEL={off:'Off',low:'Low',medium:'Medium',high:'High',xhigh:'xhigh',max:'Max',ultra:'Ultra',persistent:'Persistent'}
const key=location.hash.slice(1)||sessionStorage.keyDesk
sessionStorage.keyDesk=key
history.replaceState(null,'','/')
let reload
try{reload=JSON.parse(sessionStorage.getItem('tolunce-reload-draft')||'null')}catch{}
const editor=$('msg'),dialog=$('dialog'),scrollBox=$('scroll'),drafts=new Map(Object.entries(reload?.draft||{})),sending=new Set()
let id=reload?.id||sessionStorage.activeGroup||'', t, data, seq=0, timer, toastTimer, composing=false, lastFeed='', oldRevision=''
const settingLabel=x=>x==='auto'?'自动':(EFFORT_LABEL[x]||x)
const uiLang='zh',confirmAction=async(a,b)=>confirm(a+'？\n'+b)
let wfList=[],wfDraft=null,wfSel=null,wfTab='advanced',wfNotice='',wfBusy=false,wfNatural=''
async function api(op,o={}){
 const r=await fetch('/api',{method:'POST',headers:{'X-Desk':key,'Content-Type':'application/json'},body:JSON.stringify({op,id,...o})})
 if(r.status===403)throw Error('请从桌面快捷方式重新打开')
 const j=await r.json();if(j.error)throw Error(j.error)
 return j.result
}
function note(msg){
 clearTimeout(toastTimer);$('toast').textContent=msg;$('toast').hidden=false
 toastTimer=setTimeout(()=>$('toast').hidden=true,4400)
}
function error(e){if(dialog.open)$('warning').textContent=e.message||e;else note(e.message||String(e))}
function modal(title,html){
 dialog.classList.remove('wfDialog');$('head').textContent=title;$('warning').textContent=''
 $('modal').innerHTML=html;if(!dialog.open)dialog.showModal();$('modal').scrollTop=0
}
$('close').onclick=()=>dialog.close()
dialog.onclose=()=>editor.focus()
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
function badge(x){return '<i class="avatar '+(x==='DS'?'blue':x==='我'?'me':'')+'">'+esc(x.includes(':')?x.split(':')[0].slice(0,2).toUpperCase():x.slice(0,3))+'</i>'}
function messageView(m,i){
 const text=m.text||'', who=m.who||'成员'
 const tool=/<<\s*TOOL_CALL|<tool_call>|[|｜]DSML/i.test(text)
 const tech=/```|^diff --git|^@@ |^\s*[{[]["\n]|^\s*(?:Get-ChildItem|powershell|Write-Output|Traceback|PS [A-Z]:)/mi.test(text)
 const long=tool||tech||text.length>350||text.split('\n').length>7||m.superseded
 const label=tool?'工具请求':m.superseded?'已中断的回复':m.phase==='plan'?'任务分工':tech?'代码与详情':who==='我'?'完整要求':'完整回复'
 const desc=tool?toolBrief(text):m.superseded?'本次回复已中断，不再用于后续协作。':brief(text)
 const time=new Date(1000*m.at).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'})
 const meta=[m.persona?.replace(/^(①|②|③) (GPT|DS) /,'$1 '),m.model!==who?m.model:'',m.effort,m.steer?'插嘴 · '+m.delivery:'',m.superseded?'已中断':m.partial?(t.running?'处理中':'未完成'):'',time].filter(Boolean)
 return '<article class="'+(who==='我'?'mine':'')+'"><div class="by">'+badge(who)+'<b>'+esc(who)+'</b><small>'+esc(meta.join('　'))+'</small></div>'+
 (long?fold('m'+i,label,text,desc):'<div class="plain"><div>'+esc(text||(m.partial?'正在处理…':'')).replace(/\n?\[(PASS|REVISE)\]$/,(s,a)=>a==='PASS'?'　✓ 已通过':'　需修改')+'</div><button class="copy">复制</button></div>')+'</article>'
}
function feed(){
 const sig=JSON.stringify([id,t.running,t.messages,t.events,t.contextStart,t.error])
 if(lastFeed===sig)return
 const changed=$('feed').dataset.id!==id
 const end=changed||scrollBox.scrollHeight-scrollBox.scrollTop-scrollBox.clientHeight<90
 const opened=new Map(changed?[]:[...$('feed').querySelectorAll('details[open]')].map(el=>[el.dataset.key,el.querySelector('pre').scrollTop]))
 const list=t.messages.map((m,i)=>[m.at,messageView(m,i)]).concat(t.events.map((e,i)=>[e.at,eventView(e,i)]))
 if(t.contextStart)list.push([(t.messages[t.contextStart]?.at||Date.now()/1000)-.001,'<div class="boundary">上方消息只作留档 · 不发送给群成员</div>'])
 const html=list.sort((a,b)=>a[0]-b[0]).map(x=>x[1]).join('')
 $('feed').innerHTML=html||'<div class="empty"><img src="/icon.ico"><h2>开始群聊</h2><p>发给全群，由第一位成员拆解需求、安排分工。</p><button data-do="flow">查看工作流</button><button data-do="project">选择项目</button></div>'
 if(t.error&&!t.running)$('feed').insertAdjacentHTML('beforeend','<p class="error">'+esc(t.error)+'</p>')
 $('feed').dataset.id=id; lastFeed=sig
 for(const el of $('feed').querySelectorAll('details'))if(opened.has(el.dataset.key)){el.open=true;el.querySelector('pre').scrollTop=opened.get(el.dataset.key)}
 if(end)scrollBox.scrollTop=scrollBox.scrollHeight
}
function setHTML(el,s){if(el.cache!==s){el.innerHTML=s;el.cache=s}}
function render(){
 $('title').textContent=t.title==='新任务'?'新群聊':t.title
 $('status').textContent=t.status
 $('project').textContent=t.project?t.project.split(/[\\/]/).pop()+' · '+(t.allowEdits?'可修改':'只读'):'选择项目'
 $('project').title=t.project||''
 setHTML($('groups'),data.tasks.map(x=>'<button class="'+(x.id===id?'active':'')+'" data-id="'+esc(x.id)+'" title="'+esc(x.title)+'">'+esc(x.title)+'</button>').join(''))
 const w=t.groupFlow
 const members=w.nodes.filter(x=>x.type==='agent')
 const settings='<h4>工作流<button data-do="flow">编辑</button></h4><b>'+esc(w.name)+'</b>'+
 members.map(x=>'<div class="member">'+badge(x.role)+'<span>'+esc(x.role)+' <small>'+esc(x.title.replace(/GPT |DS /g,''))+'</small></span></div>').join('')+
 '<h4>群项目<button data-do="project">设置</button></h4><div class="path">'+esc(t.project||'未绑定 · 不能访问项目文件')+'</div>'+
 (t.legacyProject?'<p>旧项目需要重新选择</p>':'')+
 '<h4>共享技能<button data-do="skills">管理</button></h4><p>'+esc(t.allSkills?'全库可用 · '+data.skillCount+' 项':'仅已选的 '+t.skills.length+' 项')+'</p>'+
 [...t.skillNames,...(t.autoSkills||[]).map(x=>'匹配 · '+x.name)].map(x=>'<span class="chip">'+esc(x)+'</span>').join('')+
 ((t.assignments||[]).length?'<h4>任务分工</h4>'+t.assignments.map(x=>'<div class="task"><small>'+esc(x.member+' · '+x.status)+'</small><div>'+esc(x.task)+'</div><small>验收 · '+esc(x.accept)+'</small></div>').join(''):'')
 setHTML($('settings'),settings+longHorizonHTML(t))
 if(t.error&&!t.running)$('status').title=t.error
 else $('status').title=''
 editor.maxLength=t.running?20000:40000
 $('send').textContent=t.running?'插嘴 ↑':'发送 ↑'
 $('stop').hidden=!t.running
 $('hint').textContent=t.running?'插话会更新当前步骤':'Shift + Enter 换行'
 editor.placeholder=t.running?'补充要求，或纠正当前方向…':'发消息给全群'
 feed()
}
async function sync(){
 clearTimeout(timer)
 const s=++seq
 try{
  const x=await api('state')
  if(s!==seq)return
  if(!x.groupVersion)throw Error('正在切换协作服务…')
  if(oldRevision&&x.uiRevision!==oldRevision&&!dialog.open&&sending.size===0){
   sessionStorage.setItem('tolunce-reload-draft',JSON.stringify({id,msg:editor.value,draft:Object.fromEntries(drafts)}));location.reload();return
  }
  oldRevision=x.uiRevision;data=x
  const change=t?.id!==x.current.id
  t=x.current;id=t.id;sessionStorage.activeGroup=id
  if(change){
   editor.value=(reload?.id===id?reload.msg:drafts.get(id))??''
   reload=null;sessionStorage.removeItem('tolunce-reload-draft');resize();editor.focus()
  }
  render()
 }catch(e){$('status').textContent=e.message;console.error(e)}
 finally{if(s===seq)timer=setTimeout(sync,t?.running?620:2200)}
}
function resize(){editor.style.height='auto';editor.style.height=Math.min(205,Math.max(62,editor.scrollHeight))+'px';drafts.set(id,editor.value)}
editor.oninput=resize
editor.oncompositionstart=()=>composing=true
editor.oncompositionend=()=>composing=false
editor.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing&&!composing&&e.keyCode!==229&&!e.shiftKey){e.preventDefault();if(!e.repeat)send()}}
async function send(){
 if(!t||t.id!==id||composing||sending.has(id))return
 const text=editor.value,g=id
 if(!text.trim())return editor.focus()
 sending.add(g);editor.value='';resize();editor.focus()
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
$('new').onclick=async()=>{try{id=await api('new');await sync()}catch(e){error(e)}}
$('title').onclick=async()=>{const title=prompt('群名',t.title);if(title?.trim())await api('rename',{title}).then(sync).catch(error)}
$('info').onclick=()=>document.body.classList.toggle('toggle')
$('hide').onclick=$('info').onclick


const LH_STATUS={running:'运行中',completed:'已完成',paused:'已暂停',needs_revision:'需修改',stopped:'已停止',error:'异常'}
const LH_LEDGER={verified:'通过',rejected:'未通过',paused:'暂停'}
function longHorizonHTML(x){
 const l=x.longHorizon
 if(!l||!l.runId)return ''
 const st=LH_STATUS[l.status]||l.status||''
 const stats='第 '+esc(l.round||1)+' 轮 · 压缩 '+esc(l.compressionCycles||0)+' 次 · 账本 '+esc(l.ledgerEntries||0)+' 条 · 记忆命中 '+esc(l.memoryHits||0)+' 次'
 const budget='交接包 '+esc(l.lastContextChars||0)+' / '+esc(l.contextBudget||0)+' 字符 · 实际请求 '+esc(l.lastRequestChars||0)+' 字 · 原始产出 '+esc(l.outputs||0)+' 份'
 return '<div class="proposal lhInfo"><b>长程上下文 · '+esc(st)+'</b><p>'+stats+'</p><p>'+budget+'</p><div class="row"><button data-a="lhInfo" data-v="'+esc(l.runId)+'">查看长程档案</button><button data-a="lhOpen" data-v="'+esc(l.runId)+'">打开档案目录</button></div></div>'
}
function openLhArchive(d){
 const s=d.summary||{},st=LH_STATUS[s.status]||s.status||''
 const ledger=(d.ledger||[]).slice(-40).map(row=>'<div class="lhLedgerRow"><span class="chip">R'+esc(row.round||0)+' · '+esc(LH_LEDGER[row.status]||row.status||'')+'</span> '+esc(row.summary||'')+' <small>'+esc(row.evidence||'')+'</small></div>').join('')||'<p class="muted">尚无验收记录</p>'
 const artifacts=(d.artifacts||[]).map(a=>'<li><code>'+esc(a.path)+'</code> <small>'+esc(a.node||'')+' · R'+esc(a.round||'')+' · +'+esc(a.added||0)+'/-'+esc(a.removed||0)+'</small></li>').join('')||'<li class="muted">尚无本机工具记录的改动文件</li>'
 const workers=(d.workers||[]).slice().reverse().map(w=>'<li><code>'+esc(w.file)+'</code> <small>R'+esc(w.round||0)+' · '+esc(w.node||'')+' · '+esc(w.role||'')+' · '+esc(w.chars||0)+' 字符 · '+(w.receiptValid?'有交接回执':'无结构化回执')+'</small></li>').join('')||'<li class="muted">尚无产出</li>'
 const memory=(d.memory||[]).map(m=>'<li><span class="chip">'+esc(m.kind||'fact')+'</span> '+esc(m.text||'')+' <small>'+esc(m.evidence||m.runId||'')+'</small></li>').join('')||'<li class="muted">暂无有效长期记忆</li>'
 const html='<div class="lhArchive"><div class="lhStats"><span class="chip">'+esc(st)+'</span><span>第 '+esc(s.round||1)+' 轮</span><span>压缩 '+esc(s.compressionCycles||0)+' 次</span><span>待压缩 '+esc(s.pendingChars||0)+' 字符</span><span>账本 '+esc(s.ledgerEntries||0)+' 条</span><span>上下文 '+esc(s.lastContextChars||0)+' / '+esc(s.contextBudget||0)+' 字符</span><button data-a="lhOpen" data-v="'+esc(d.runId||'')+'">打开档案目录</button></div>'+
 '<details open><summary>锚定交接摘要 · handoff.md</summary><pre>'+esc(d.handoff||'')+'</pre></details>'+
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
 modal('群项目','<p>只允许读取所选项目里的文本文件。切换目录后，旧消息留在群里，不再发给成员。</p>'+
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
  $('skillList').innerHTML=rows.slice(0,limit).map(x=>'<section><label><input type="checkbox" data-sid="'+esc(x.id)+'" '+(chosen.has(x.id)?'checked':'')+'>'+esc(x.name)+'</label> <small>'+esc(x.source)+'</small><details data-view="'+esc(x.id)+'"><summary>'+esc((x.desc||'查看说明').slice(0,125))+'</summary><pre></pre></details></section>').join('')+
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
 if(b.dataset.id){id=b.dataset.id;sync()}
 if(b.classList.contains('copy'))navigator.clipboard.writeText(b.previousElementSibling.textContent).then(()=>note('已复制')).catch(error)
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
 modal('API 模型设置',html)
 $('saveApis').onclick=async e=>{
  e.target.disabled=true
  try{
   const rows=[...document.querySelectorAll('.apiProvider')].map(sec=>{const id=sec.dataset.api;return {id,apiKey:sec.querySelector('input[type=password]').value,baseUrl:sec.querySelector('input[type=text]').value,modelsText:sec.querySelector('textarea').value,clearKey:!!sec.querySelector('input[type=checkbox]')?.checked}})
   await api('saveExternalConfig',{providers:rows});dialog.close();await sync();note('API 配置已保存')
  }catch(err){$('warning').textContent=err.message||String(err);e.target.disabled=false}
 }
}


let wfDS
const WF_KIND_LABEL={agent:'成员',gate:'复核判断',parallel:'并行审查',end:'结束'}
const WF_GPT_EFFORTS=['auto','low','medium','high','xhigh','max','ultra','persistent']
const WF_DS_EFFORTS=['auto','off','low','high','max']
function wfClone(x){return JSON.parse(JSON.stringify(x))}
function wfFresh(){return {id:'',name:'新工作流',description:'',tier:'advanced',start:'n1',max_rounds:3,max_steps:18,longHorizon:false,nodes:[
 {id:'n1',type:'agent',title:'① 规划',role:'GPT',effort:'high',prompt:'根据用户任务制定简洁的执行计划与验收标准；只做规划，不执行。',x:20,y:50},
 {id:'n2',type:'agent',title:'② 执行',role:'DS',effort:'auto',prompt:'按照上游计划完成用户任务，交付可核对的成果；材料不足时说明缺口，不编造事实。',x:260,y:50}],
 edges:[{from:'n1',to:'n2',when:'always'}]}}
function wfNextId(prefix){let i=1;while(wfDraft.nodes.some(n=>n.id===prefix+i))i++;return prefix+i}
function wfNodeName(wid){let n=(wfDraft?.nodes||[]).find(n=>n.id===wid);return n?(n.title||n.id):wid}
function wfEffortOptions(role,value){const list=role==='GPT'?WF_GPT_EFFORTS:role==='DS'?WF_DS_EFFORTS:['auto'];const v=list.includes(value)?value:'auto';return list.map(x=>'<option value="'+x+'"'+(x===v?' selected':'')+'>'+esc(EFFORT_LABEL[x]||x)+'</option>').join('')}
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
  h+='<label>模型<select data-wf-field="role">'+roleOptions(n.role)+'</select></label>'
  h+='<label>思考深度<select data-wf-field="effort">'+wfEffortOptions(n.role||'DS',n.effort||'auto')+'</select></label>'
  const troles=[['','通用'],['team-lead','team-lead · 计划/拆分/总复核'],['implementer','implementer · 独立子任务实现'],['reviewer','reviewer · 只读审查'],['debugger','debugger · 只读诊断']]
  h+='<label>团队角色<select data-wf-field="teamRole">'+troles.map(([v,t])=>'<option value="'+v+'"'+((n.teamRole||'')===v?' selected':'')+'>'+t+'</option>').join('')+'</select></label>'
  const owns=Array.isArray(n.owns)?n.owns.join(', '):(n.owns||'')
  h+='<label>文件所有权（只可修改这些路径）<input data-wf-field="owns" value="'+esc(owns)+'" placeholder="如 src/a.py, tests/**"></label>'
  h+='<small class="muted">只有 implementer 可在 owns 范围写入；其他团队角色只读。第一位拆分需求，最后一位汇总复核。</small>'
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
 const list=wfList.map(w=>'<button class="wfItem '+(w.id===wfDraft.id?'sel ':'')+(w.tier==='simple'?'simple':'advanced')+'" data-a="wfPick" data-v="'+esc(w.id)+'"><b>'+esc(w.name||'未命名')+'</b><small>'+esc(w.tier==='simple'?'文字描述':'流程图')+' · '+(w.nodes||[]).length+' 个节点'+(w.longHorizon?' · 长程':'')+'</small></button>').join('')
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
   '<div class="wfEdit"><div class="wfCanvasWrap"><div class="wfCanvas" id="wfCanvas" style="width:760px;height:420px"><svg id="wfEdges" width="760" height="420" aria-hidden="true">'+wfEdgeMarkup()+'</svg>'+nodes+'</div><small class="muted">拖动节点可调整位置</small></div>'+wfInspectorHTML()+'</div>'+
   '<div class="wfSettingsRow"><label>最大复核轮次<input type="number" min="1" max="8" data-wf-meta="max_rounds" value="'+esc(wfDraft.max_rounds||3)+'"></label><label>最多执行节点数<input type="number" min="1" max="40" data-wf-meta="max_steps" value="'+esc(wfDraft.max_steps||16)+'"></label><label class="wfLhToggle" title="原始产出落盘、锚定摘要按增量压缩、验收账本与跨会话记忆"><input type="checkbox" data-wf-meta="longHorizon" '+(wfDraft.longHorizon?'checked':'')+'>长程上下文 · 契约 / 交接 / 压缩 / 记忆</label><span class="wfEdgeList">'+edgeList+'</span></div>'+
   '<div class="row wfActions"><button data-a="wfAddAgent">＋ 成员</button><button data-a="wfAddGate">＋ 复核判断</button><button data-a="wfAddEnd">＋ 结束</button><span class="grow"></span><button class="primary" data-a="wfSave" '+(wfBusy?'disabled':'')+'>保存</button></div>'
 }
 $('modal').innerHTML='<div class="wfWrap"><div class="wfSide"><div class="row"><b>我的工作流</b><button data-a="wfNew">＋ 新建</button></div><div class="wfList">'+(list||'<span class="muted">暂无工作流</span>')+'</div></div><div class="wfMain"><div class="wfHead"><div class="wfTabbar"><button data-a="wfTab" data-v="natural" class="'+(wfTab==='natural'?'selected':'')+'">文字描述</button><button data-a="wfTab" data-v="advanced" class="'+(wfTab==='advanced'?'selected':'')+'">流程图</button></div><span class="grow"></span>'+(wfDraft.id?'<button data-a="wfDelete" title="删除此工作流">删除</button>':'')+'<button class="primary" data-a="wfUse" '+(wfBusy?'disabled':'')+'>保存并用于本群</button></div><div class="wfNotice" role="status">'+esc(wfNotice||'')+'</div>'+main+'<div class="warning" style="color:#c45039"></div></div></div>'
 wireWfCanvas()
 const ds=document.createElement('select')
 ds.title="群内 DeepSeek 型号"
 ds.innerHTML=Object.entries(data.dsModels).map(([k,v])=>'<option value="'+esc(k)+'">'+esc(v)+'</option>').join('')
 ds.value=wfDS;ds.onchange=()=>wfDS=ds.value
 document.querySelector('.wfHead').prepend(ds)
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
  let saved=await api('workflowSave',{flow:wfDraft})
  wfDraft=wfClone(saved);wfList=await api('workflows');wfSel=(wfDraft.nodes||[]).some(n=>n.id===wfSel)?wfSel:wfDraft.start
  wfBusy=false;wfNotice='已保存：'+wfDraft.name;paintWorkflow();return true
 }catch(e){wfBusy=false;wfNotice='保存失败：'+(e.message||e);paintWorkflow();return false}
}
async function wfAction(a,v,el){
 if(wfBusy&&['wfCompose','wfSave','wfUse','wfDelete'].includes(a))return
 if(a==='wfNew'){wfDraft=wfFresh();wfSel=wfDraft.start;wfTab='advanced';wfNatural='';wfNotice='未保存';paintWorkflow();return}
 if(a==='wfPick'){const w=wfList.find(x=>x.id===v);if(!w)return;wfDraft=wfClone(w);wfSel=wfDraft.start||(wfDraft.nodes[0]||{}).id||null;wfTab='advanced';wfNatural=w.description||'';wfNotice='';paintWorkflow();return}
 if(a==='wfTab'){wfTab=v==='natural'?'natural':'advanced';if(wfTab==='advanced'&&!wfSel)wfSel=wfDraft.start||(wfDraft.nodes[0]||{}).id;wfNotice='';paintWorkflow();return}
 if(a==='wfCompose'){
  const text=($('wfNatural')?.value||'').trim();if(!text)return note('请填写分工和复核规则')
  wfNatural=text;wfBusy=true;wfNotice='正在生成流程图…';paintWorkflow()
  try{
   const r=await api('workflowCompose',{text});wfDraft=wfClone(r.flow);wfSel=wfDraft.start;wfTab='advanced';wfBusy=false
   wfNotice=(r.warning?'⚠ '+r.warning+'。':'')+'草稿已生成，请检查节点。';paintWorkflow()
  }catch(e){wfBusy=false;wfNotice='生成失败：'+(e.message||e);paintWorkflow()}
  return
 }
 if(a==='wfSave'){await wfSaveCurrent();return}
 if(a==='wfUse'){
  if(!(await wfSaveCurrent()))return
  await api('useWorkflow',{flow:wfDraft,dsModel:wfDS});wfNotice=''
  dialog.classList.remove('wfDialog');dialog.close();await sync();note('已选择工作流：'+wfDraft.name);$('msg').focus();return
 }
 if(a==='wfDelete'){
  if(!wfDraft.id||!await confirmAction('删除工作流',wfDraft.name+'\n'+(uiLang==='en'?'Existing chats will be kept.':'已有的对话记录会保留。'),'删除',true))return
  try{await api('workflowDelete',{workflowId:wfDraft.id});wfList=await api('workflows');wfDraft=wfList.length?wfClone(wfList[0]):wfFresh();wfSel=wfDraft.start||null;wfTab='advanced';wfNatural=wfDraft.description||'';wfNotice='已删除';paintWorkflow()}catch(e){wfNotice='删除失败：'+(e.message||e);paintWorkflow()}
  return
 }
 if(a==='wfAddAgent'){const id=wfNextId('n');wfDraft.nodes.push({id,type:'agent',teamRole:'implementer',owns:'',title:'成员 '+id,role:'DS',effort:'auto',prompt:'你是成员。根据上游输入和用户任务完成分配给你的工作；不确定时说明缺口，不编造事实。',x:20+((wfDraft.nodes.length%3)*230),y:Math.min(282,40+(Math.floor(wfDraft.nodes.length/3)*140))});wfSel=id;wfNotice='';paintWorkflow();return}
 if(a==='wfAddGate'){const id=wfNextId('g');wfDraft.nodes.push({id,type:'gate',title:'复核判断',x:20+((wfDraft.nodes.length%3)*230),y:Math.min(282,40+(Math.floor(wfDraft.nodes.length/3)*140))});wfSel=id;wfNotice='';paintWorkflow();return}
 if(a==='wfAddEnd'){const id=wfNextId('e');wfDraft.nodes.push({id,type:'end',title:'完成',x:20+((wfDraft.nodes.length%3)*230),y:Math.min(282,40+(Math.floor(wfDraft.nodes.length/3)*140))});wfSel=id;wfNotice='';paintWorkflow();return}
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
 if(el.dataset.wfMeta){wfDraft[el.dataset.wfMeta]=el.type==='checkbox'?el.checked:el.value;return}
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
  if(node){node.title=node.title.replace(/^(①|②|③) (GPT|DS) /,'$1 ');node.role=el.value;const allowed=node.role==='GPT'?WF_GPT_EFFORTS:WF_DS_EFFORTS;if(!allowed.includes(node.effort))node.effort='auto';paintWorkflow()}
 }
})
async function openWorkflows(){
 wfNotice='';wfBusy=false
 try{wfList=await api('workflows')}catch(e){return note(e.message||String(e))}
 wfDraft=wfClone(t.groupFlow);wfDS=t.dsModel||'deepseek-flash'
 wfTab='advanced';wfSel=wfDraft.start||(wfDraft.nodes[0]||{}).id||null;wfNatural=wfDraft.tier==='simple'?(wfDraft.description||''):''
 modal('工作流','');dialog.classList.add('wfDialog');paintWorkflow()
}
$('workflows').onclick=openWorkflows

sync()
