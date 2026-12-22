'use strict'
const $=s=>document.getElementById(s),esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const EFFORT_LABEL={off:'Off',low:'Low',medium:'Medium',high:'High',xhigh:'xhigh',max:'Max',ultra:'Ultra',persistent:'Persistent'}
const key=location.hash.slice(1)||sessionStorage.keyDesk
sessionStorage.keyDesk=key
history.replaceState(null,'','/')
let reload
try{reload=JSON.parse(sessionStorage.getItem('Seow-reload-draft')||sessionStorage.getItem('tolunce-reload-draft')||'null')}catch{}
const editor=$('msg'),dialog=$('dialog'),scrollBox=$('scroll'),drafts=new Map(Object.entries(reload?.draft||{})),sending=new Set()
let id=reload?.id||sessionStorage.activeGroup||'', t, data, seq=0, timer, toastTimer, composing=false, lastFeed='', oldRevision=''
let pendingRoom='', navigation=0
let quotaBusy=false, tasksOpen=false
async function api(op,o={}){
 const r=await fetch('/api',{method:'POST',signal:op==='state'?AbortSignal.timeout(15000):undefined,headers:{'X-Desk':key,'Content-Type':'application/json'},body:JSON.stringify({op,id,...o})})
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
 dismiss();dialog.classList.remove('wfDialog','appearanceDialog','labDialog');$('close').disabled=false;$('head').textContent=title;$('warning').textContent=''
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
 const raw=String(e.raw||e.diff||(Array.isArray(e.lines)?e.lines.join('\n'):e.lines)||e.summary||'')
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
const LONG_MESSAGE_CHARS=600
function longLead(text){
 const lines=text.split(/\r?\n/).map(x=>x.trim()).filter(x=>x&&!/^```/.test(x)&&!/^\|?[\s:|-]+\|?$/.test(x))
 const raw=lines[0]||text.trim()
 const plain=raw.replace(/^#{1,6}\s+/,'').replace(/^[-*+]\s+/,'').replace(/^>\s*/,'').replace(/[`*_]/g,'').replace(/\s*\|\s*/g,' · ').trim()
 const first=plain.split(/[。！？]/)[0]
 return first.slice(0,82)+(first.length>82||plain.length>first.length?'…':'')
}
function longMessageHTML(text,index,mine){
 const count=text.length.toLocaleString('zh-CN')
 return '<details class="longMsg" data-key="lm'+index+'"><summary>'+
  '<span class="longTag">'+(mine?'长消息':'长回复')+'</span>'+
  '<span class="longLead">'+esc(longLead(text))+'</span>'+
  '<span class="longCount">'+count+' 字</span></summary>'+
  '<div class="longBody"><div class="prose">'+(mine?esc(text):richText(text))+'</div></div></details>'
}
function messageView(m,i){
 const text=String(m.text??''), who=String(m.who||'成员'), mine=who==='我'
 const tool=/<<\s*TOOL_CALL|<tool_call>|[|｜]DSML/i.test(text)
 const time=m.at?new Date(1000*m.at).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'}):''
 const meta=[m.imageCount?m.imageCount+' 张图片 · '+(m.vision==='ocr'?'本机 OCR':m.vision):'',m.persona?.replace(/^[①-⑳] (GPT|DS) /,''),m.model!==who?m.model:'',m.effort,m.steer?'补充 · '+m.delivery:'',m.superseded?'已中断':m.partial?(t.running?'处理中':'未完成'):'',time].filter(Boolean)
 const folded=tool||m.superseded
 const isLong=!folded&&!m.partial&&text.length>=LONG_MESSAGE_CHARS
 const content=folded?fold('m'+i,tool?'工具请求':'已中断的回复',text,tool?toolBrief(text):brief(text)):
  isLong?longMessageHTML(text,i,mine):
  '<div class="prose">'+(mine?esc(text):richText(text||(m.partial?'正在处理…':'')))+'</div>'
 return '<article class="'+(mine?'mine':'')+'" data-who="'+esc(who)+'"><div class="by">'+(mine?'':badge(who,m,i===t.messages.length-1))+'<b>'+esc(modelName(who))+'</b><small>'+esc(meta.join(' · '))+'</small>'+
 '<button class="icon copy" data-copy="'+i+'" title="复制消息" aria-label="复制消息">'+icon('copy')+'</button></div>'+content+'</article>'
}
function feed(entering){
 const sig=JSON.stringify([id,activity,t.running,t.status,t.messages,t.events,t.contextStart,t.error,appearanceState,t.researchRuns])
 if(lastFeed===sig)return
 const box=$('feed'), changed=box.dataset.id!==id, previousCount=Number(box.dataset.messages||0)
 const end=changed||scrollBox.scrollHeight-scrollBox.scrollTop-scrollBox.clientHeight<90
 const opened=new Map(changed?[]:[...box.querySelectorAll('details[open]')].map(el=>[el.dataset.key,el.querySelector('pre')?.scrollTop||0]))
 const list=activity?t.events.map((e,i)=>[e.at,eventView(e,i)]):t.messages.map((m,i)=>[m.at,messageView(m,i)])
 if(!activity){
  for(const r of t.researchRuns||[])list.push([r.finished||r.at,labCard(r)])
  t.events.forEach((e,i)=>{if(e.type==='edit'||e.status==='error'||e.status==='warn')list.push([e.at,eventView(e,i)])})
  if(t.contextStart)list.push([(t.messages[t.contextStart]?.at||Date.now()/1000)-.001,'<div class="boundary">上方消息仅留档，群成员不会收到</div>'])
 }
 box.innerHTML=(activity?'<h2>运行记录</h2>':'')+list.sort((a,b)=>a[0]-b[0]).map(x=>x[1]).join('')
 if(activity&&!list.length)box.insertAdjacentHTML('beforeend','<p class="muted">还没有运行记录。群成员的工具调用和文件改动会显示在这里。</p>')
 if(t.error&&!t.running)box.insertAdjacentHTML('beforeend','<p class="error">'+esc(t.error)+'</p>')
 if(t.running&&!activity&&!t.messages.some(m=>m.partial))box.insertAdjacentHTML('beforeend','<div class="working"><i class="signal"></i>'+esc(t.status)+'</div>')
 box.dataset.id=id;box.dataset.messages=t.messages.length;lastFeed=sig
 for(const el of box.querySelectorAll('details'))if(opened.has(el.dataset.key)){el.open=true;const pre=el.querySelector('pre');if(pre)pre.scrollTop=opened.get(el.dataset.key)}
 if(end)scrollBox.scrollTop=scrollBox.scrollHeight
 if(!entering&&end&&!activity&&t.messages.length>previousCount){
  // Streaming edits replace the markup but must not replay message entrances.
  const articles=box.querySelectorAll('article')
  enter(articles[articles.length-1],0,8,210)
 }
}
function setHTML(el,s){if(el.cache!==s){el.innerHTML=s;el.cache=s}}

// Model quota window (collapsed by default; native details handles expand/collapse)
function quotaClock(ts,dated=false){
 const n=Number(ts)
 if(!n)return ''
 const d=new Date(n*1000),pad=x=>String(x).padStart(2,'0'),now=new Date()
 const hm=pad(d.getHours())+':'+pad(d.getMinutes())
 if(!dated&&d.toDateString()===now.toDateString())return hm
 return (d.getMonth()+1)+'月'+d.getDate()+'日 '+hm
}
function quotaMoney(value,currency,digits=4){
 if(value==null)return '—'
 const n=Number(value)
 if(!Number.isFinite(n))return '—'
 const symbol=currency==='CNY'?'¥':currency==='USD'?'$':(currency?String(currency)+' ':'')
 return symbol+n.toFixed(digits)
}
function quotaClamp(value){const n=Number(value);return Number.isFinite(n)?Math.max(0,Math.min(100,n)):0}
function quotaLevel(n){return n<=10?'low':n<=30?'mid':'ok'}
function quotaGptHTML(g){
 const wins=Array.isArray(g?.windows)?g.windows:[]
 let rows=''
 for(const w of wins){
  const rem=quotaClamp(w.remainingPercent),used=quotaClamp(w.usedPercent),level=quotaLevel(rem)
  const reset=w.resetsAt?' · '+esc(quotaClock(w.resetsAt,true))+' 重置':''
  rows+='<div class="quotaWin"><div class="quotaWinHead"><span>'+esc(w.label||'额度窗口')+'</span><b class="'+level+'">剩余 '+Math.round(rem)+'%</b></div>'+
   '<div class="quotaMeter '+level+'" role="progressbar" aria-label="'+esc(w.label||'额度')+'剩余比例" aria-valuemin="0" aria-valuemax="100" aria-valuenow="'+Math.round(rem)+'"><i style="width:'+rem+'%"></i></div>'+
   '<div class="quotaSub">已用 '+Math.round(used)+'%'+reset+'</div></div>'
 }
 if(!rows)rows='<p class="quotaEmpty">'+(g?.error?'额度读取失败，可点刷新重试。':'正在读取 Codex 额度…')+'</p>'
 let meta=''
 if(g?.error&&wins.length)meta=' · 刷新失败，显示上次结果'
 else if(g?.stale)meta=' · 数据较旧'
 const stamp=g?.updatedAt?'<small>'+esc(quotaClock(g.updatedAt,true))+' 更新'+esc(meta)+'</small>':''
 return '<section class="quotaGroup"><div class="quotaGroupHead"><b>GPT</b><span>Codex 本机额度</span>'+stamp+'</div>'+rows+'</section>'
}
function quotaDeepSeekHTML(d){
 const issue=d?.error&&d?.balance!=null?' · 同步失败':d?.stale?' · 待同步':''
 const stamp=d?.updatedAt?'<small>'+esc(quotaClock(d.updatedAt,true))+' 同步'+esc(issue)+'</small>':''
 let body=''
 if(d?.balance==null)body='<p class="quotaEmpty">'+(d?.error?'DeepSeek 账户余额读取失败，可点刷新重试。':'正在读取 DeepSeek 账户余额…')+'</p>'
 else{
  const today=d.todayUsage!=null?'<span>今日已用 '+esc(quotaMoney(d.todayUsage,d.currency))+'</span>':''
  body='<div class="quotaBalanceMain"><strong>'+esc(quotaMoney(d.balance,d.currency))+'</strong>'+today+'</div>'
 }
 return '<section class="quotaGroup"><div class="quotaGroupHead"><b>DeepSeek</b><span>DeepSeek Harness 余额</span>'+stamp+'</div>'+body+'</section>'
}
function quotaOthersHTML(list){
 const configured=(Array.isArray(list)?list:[]).filter(x=>x.configured)
 let body=''
 if(!configured.length){
  body='<p class="quotaEmpty">尚未配置外部模型。可在左侧「模型服务」接入 Gemini、Qwen 或 OpenAI 兼容 API。本版本不提供 Claude / Anthropic 接口。</p>'
 }else{
  body=configured.map(x=>'<div class="quotaProvider"><b>'+esc(x.label||x.id||'API')+'</b><span>已配置 · '+esc(Number(x.modelCount)||0)+' 个模型</span></div>').join('')+
   '<p class="quotaNote">外部服务按量计费，各家 API 未提供统一的剩余额度查询；额度以服务商控制台为准。</p>'
 }
 return '<section class="quotaGroup"><div class="quotaGroupHead"><b>其他模型</b><span>外部 API</span></div>'+body+'</section>'
}
function quotaBrief(q){
 if(!q)return '读取中…'
 const g=q.gpt||{},d=q.deepseek||{}
 let gp='GPT 读取中…'
 if(g.windows?.length){const w=g.windows[0];gp='GPT '+String(w.label||'')+' '+Math.round(quotaClamp(w.remainingPercent))+'%'}
 else if(g.error)gp='GPT 待刷新'
 const ds=d.balance==null?(d.error?'DS 待同步':'DS 读取中…'):'DS '+quotaMoney(d.balance,d.currency,2)
 const external=(Array.isArray(q.others)?q.others:[]).filter(x=>x.configured).length
 return gp+' · '+ds+(external?' · 外部 '+external:'')
}
function renderQuotas(q){
 if(!$('quotaBody'))return
 $('quotaBrief').textContent=quotaBrief(q)
 const busy=quotaBusy||!!q?.refreshing
 const html='<div class="quotaTop"><b>模型额度</b><span>本机快照</span><button type="button" id="quotaRefresh"'+(busy?' disabled':'')+'>'+(busy?'刷新中…':'刷新')+'</button></div>'+
  quotaGptHTML(q?.gpt||{})+quotaDeepSeekHTML(q?.deepseek||{})+quotaOthersHTML(q?.others||[])+
  '<p class="quotaFoot">额度来自本机账户与用量记录，可能滞后；点击刷新重新读取。</p>'
 setHTML($('quotaBody'),html)
}
async function refreshQuotas(){
 if(quotaBusy)return
 quotaBusy=true;renderQuotas(data?.quotas)
 try{await api('quotaRefresh')}
 catch(e){quotaBusy=false;error(e);renderQuotas(data?.quotas);return}
 setTimeout(()=>{quotaBusy=false;sync()},1300)
}
document.addEventListener('pointerdown',e=>{const w=$('quotaWindow');if(w?.open&&!w.contains(e.target))w.open=false},true)
document.addEventListener('toggle',e=>{if(e.target.id==='taskFold')tasksOpen=e.target.open},true)

// Room navigation and keyboard actions
const shell=document.body, inspector=document.querySelector('aside')
const compact=matchMedia('(max-width: 780px)')
const overlay=matchMedia('(max-width: 1120px)')
const reduced=matchMedia('(prefers-reduced-motion: reduce)')
const composer=document.querySelector('.compose'),footer=document.querySelector('footer')
const motions=new WeakMap()
function canMove(){return !reduced.matches&&!document.hidden&&!!Element.prototype.animate}
function motionPreference(){
 shell.classList.toggle('suspended',document.hidden)
 if(!canMove())for(const a of document.getAnimations())if(a.id==='seow')a.cancel()
}
document.addEventListener('visibilitychange',motionPreference)
reduced.addEventListener('change',motionPreference)
motionPreference()
function glide(el,from,duration,delay=0,pseudoElement=null){
 if(!el||!canMove())return
 motions.get(el)?.cancel()
 const animation=el.animate([from,{}],{id:'seow',duration,delay,pseudoElement,fill:'backwards',easing:'cubic-bezier(.2,.75,.22,1)'})
 motions.set(el,animation)
}
function enter(el,x=0,y=8,duration=200,delay=0){
 glide(el,{opacity:0,transform:'translate('+x+'px,'+y+'px)'},duration,delay)
}
// Keep just the outgoing feed in its old viewport for the cross-fade. Reuse
// its nodes instead of cloning history. The new feed is interactive immediately.
function fadeFeed(direction){
 const old=$('feed'),scroll=scrollBox.scrollTop,opacity=getComputedStyle(scrollBox).opacity
 if(!old.childElementCount||Number(opacity)<.15)return
 const next=document.createElement('div')
 next.id='feed'
 const top=scrollBox.offsetTop,height=scrollBox.clientHeight,width=old.offsetWidth
 old.replaceWith(next)
 old.removeAttribute('id');old.className='leavingFeed';old.inert=true
 Object.assign(old.style,{top:top+'px',height:height+'px',width:width+'px'})
 scrollBox.before(old)
 old.scrollTop=scroll
 const exit=old.animate([{opacity},{opacity:0,transform:'translate('+(-direction*10)+'px,'+(direction?0:-6)+'px)'}],
  {duration:115,easing:'ease-out',id:'seow',fill:'forwards'})
 exit.onfinish=exit.oncancel=()=>old.remove()
}
// Measure only on navigation. The live editor follows its previous position,
// even when a second click interrupts a transition. No timers gate input.
function viewBefore(home){
 const moving=$('feed').dataset.id!==id||home!==shell.classList.contains('home')||activity!==shell.classList.contains('logs')
 if(!moving||!canMove())return null
 const initial=shell.classList.contains('loading'),logs=shell.classList.contains('logs')
 const wasHome=shell.classList.contains('home')
 const top=initial||logs||activity?null:composer.getBoundingClientRect().top
 const row=document.querySelector('#groups .active')?.getBoundingClientRect().top
 motions.get(footer)?.cancel()
 document.querySelector('.leavingFeed')?.remove()
 const room=$('feed').dataset.id!==id
 if(!initial&&!wasHome)fadeFeed(activity?1:logs?-1:0)
 return {initial,logs,top,row,home:wasHome,room}
}
function viewAfter(prev,home){
 const active=document.querySelector('#groups .active')
 if(prev.room&&active&&!compact.matches){
  active.scrollIntoView({block:'nearest'})
  const distance=prev.row-active.getBoundingClientRect().top
  if(distance&&Math.abs(distance)<$('groups').clientHeight)
   glide(active,{transform:'translateY('+distance+'px)'},235,0,'::before')
 }
 if(prev.room&&!prev.initial){
  enter($('room'),0,5,175)
  if(!inspector.hidden)enter($('settings'),10,0)
 }
 if(home){
  enter($('cover'),0,prev.home?7:15,330,35)
  enter($('route'),0,7,220,75)
 }else{
  const direction=activity?1:prev.logs?-1:0
  enter(scrollBox,direction*14,direction?0:10,225,prev.initial?0:prev.home?40:50)
 }
 if(activity)return
 if(prev.top===null)enter(footer,0,12,255)
 else{
  const offset=prev.top-composer.getBoundingClientRect().top
  if(Math.abs(offset)>1)glide(footer,{transform:'translateY('+offset+'px)'},300)
 }
}
let activity=false
function panes(){
 const navOpen=compact.matches?shell.classList.contains('mobileNav'):!shell.classList.contains('collapsed')
 $('veil').hidden=!(compact.matches&&navOpen||overlay.matches&&!inspector.hidden)
 $('info').setAttribute('aria-expanded',String(!inspector.hidden))
 shell.classList.toggle('inspector-open',!inspector.hidden)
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
 ['搜索群聊','Ctrl K'],['新建群聊','Ctrl I'],['重命名当前群聊','F2'],['粘贴截图','Ctrl V'],['发送消息或补充要求','Enter'],['换行','Shift Enter'],['关闭窗口或侧栏','Esc']
].map(([name,key])=>'<div class="row">'+name+'<kbd>'+key+'</kbd></div>').join('')+'</div>')
document.addEventListener('keydown',e=>{
 if(dialog.open||e.isComposing)return
 if(e.key==='F2'&&t&&!t.running){e.preventDefault();renameRoom(t);return}
 if(e.key==='Escape'){if($('quotaWindow').open){$('quotaWindow').open=false;return}showInfo(false);if(activity)$('activity').click()}
 if(!(e.ctrlKey||e.metaKey)||e.altKey||e.shiftKey)return
 const btn={i:'new',k:'find'}[e.key.toLowerCase()]
 if(btn&&t&&!shell.classList.contains('loading')){e.preventDefault();$(btn).click()}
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
  const list=data.tasks.filter(x=>!x.research&&(groupName(x)+' '+x.projectName).toLowerCase().includes(q.value.trim().toLowerCase()))
  $('results').innerHTML=roomList(list,true)||'<p class="muted">找不到相符的群聊</p>'
 }
 q.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)$('results').querySelector('button')?.click()}
 q.oninput();q.focus()
}
$('title').onclick=()=>renameRoom(t)
function renameRoom(x){
 modal('修改群名','<form id="renameForm"><input id="rename" aria-label="群名" maxlength="70"><div class="saveRow"><button class="primary">保存</button></div></form>')
 $('rename').value=groupName(x);$('rename').select()
 $('renameForm').onsubmit=async e=>{
  e.preventDefault()
  const title=$('rename').value.trim()
  if(!title)return $('rename').focus()
  try{await api('rename',{title,id:x.id});dialog.close();await sync()}catch(e){error(e)}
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
$('bottom').onclick=()=>scrollBox.scrollTo({top:scrollBox.scrollHeight,behavior:canMove()?'smooth':'instant'})
scrollBox.onscroll=jumpState

function modelName(role){
 if(role==='GPT')return appearanceState.theme==='classic'?'龙妈':'GPT'
 if(role==='DS')return appearanceState.theme==='classic'?'肥鱼':'DeepSeek'
 return (data.models||[]).find(m=>m.id===role)?.label||role
}
function roleLabel(n){
 return (n.title||'').replace(/^[①-⑳]\s*/,'').replace(/^(GPT|DS)\s+/,'').replace(/^[a-z-]+ · /,'')
}
function badge(x,m,last){
 x=String(x||'?')
 return avatarMarkup(x,appearanceState,m,last)||letterAvatar(x)
}
function roster(members){
 return members.map(n=>'<div class="member">'+badge(n.role)+'<span><b>'+esc(modelName(n.role))+'</b><small>'+esc(roleLabel(n))+'</small></span></div>').join('')
}
function route(members){
 if(t.adaptive)return '<button class="routeLine" data-do="project"><span class="routeTitle">智能分工'+icon('down')+'</span><small>'+esc(t.adaptive.pair.name)+'</small></button>'
 const list=members.slice(0,3)
 return '<button class="routeLine" data-do="flow" title="查看和调整工作流">'+
 '<span class="routeTitle">'+esc(t.groupFlow?.name||'选择工作流')+icon('down')+'</span><span class="chain">'+
 list.map(n=>'<span title="'+esc(modelName(n.role)+' · '+roleLabel(n))+'">'+badge(n.role)+'<em>'+esc(roleLabel(n))+'</em></span>').join(icon('arrow'))+
 (members.length>3?'<small>+'+(members.length-3)+'</small>':'')+'</span></button>'
}
function render(change=false){
 const w=t.groupFlow||{name:'选择工作流',nodes:[]},members=(w.nodes||[]).filter(x=>x.type==='agent')
 const home=!activity&&!t.messages.length&&!t.events.length&&!t.error&&!t.running
 const prev=viewBefore(home)
 shell.classList.toggle('home',home)
 shell.classList.toggle('busy',t.running)
 shell.classList.toggle('logs',activity)
 if(change)resize()
 $('room').textContent=groupName(t)
 $('status').textContent=home?'':t.status
 $('status').title=t.error||''
 $('activity').setAttribute('aria-pressed',String(activity))
 $('activity').querySelector('span').textContent=activity?'返回对话':'运行记录'+(t.events.length?' · '+t.events.length:'')
 $('date').textContent=new Date().toLocaleDateString('zh-CN',{month:'long',day:'numeric',weekday:'long'}).replace('星期','　星期')
 if(home)$('greeting').textContent=groupName(t)==='新群聊'?'发起协作':groupName(t)
 $('pathLabel').textContent=t.project?t.project.split(/[\\/]/).pop()+' · '+(t.allowEdits?'可修改':'只读'):'选择项目'
 $('project').title=t.project||'选择项目'
 $('skillLabel').textContent='技能'+(t.skills.length?' · '+t.skills.length:'')
 $('flowLabel').textContent=t.adaptive?'智能分工':w.name
 $('flowQuick').dataset.do=t.adaptive?'project':'flow'
 $('previewRoute').hidden=!t.adaptive||t.running
 $('hint').hidden=!!t.adaptive
 $('quotaWindow').hidden=!!data.localOnly
 const chatList=recentGroups(data.tasks.filter(x=>!x.research))
 const projects=w.researchMode?recentGroups(data.tasks.filter(x=>x.research))+'<div class="caption labChats">最近群聊</div>':''
 setHTML($('groups'),projects+chatList)
 drawPictures()
 setHTML($('route'),route(members))
 const assignments=t.assignments||[]
 const tasks=assignments.map(x=>'<div class="task"><small>'+esc((x.needs?x.owner+' · ':'')+x.member+' · '+x.status)+'</small><div>'+esc(x.task)+'</div><small>验收 · '+esc(x.accept)+'</small>'+(x.needs?'<div class="muted">'+esc((x.needs.length?'依赖 '+x.needs.join('、')+' · ':'')+(x.files?.join('、')||'只读'))+'</div>':'')+'</div>').join('')
 const tasksDone=assignments.filter(x=>x.status==='已提交').length
 const taskFold=assignments.length?'<details class="taskFold" id="taskFold"'+(tasksOpen?' open':'')+'><summary><b>任务分工</b><small>'+tasksDone+' / '+assignments.length+' 已提交</small></summary><div class="taskList">'+tasks+'</div></details>':''
 const settings=w.researchMode?labDetails(members):dispatchPanel(t)+taskFold+longHorizonHTML(t)+
 (t.adaptive?'<h4>原工作流<button data-do="flow">查看</button></h4><p>'+esc(w.name)+' · 已暂停</p>':'<h4>工作流<button data-do="flow">编辑</button></h4><b>'+esc(w.name)+'</b>'+roster(members))+
 '<h4>项目<button data-do="project">设置</button></h4><div class="path">'+esc(t.project||'尚未选择项目')+'</div>'+
 (t.legacyProject?'<p>旧项目需要重新选择</p>':'')+
 '<h4>共享技能<button data-do="skills">管理</button></h4><p>'+esc(t.allSkills?'全库可用 · '+data.skillCount+' 项':'仅已选的 '+t.skills.length+' 项')+'</p>'+
 [...(t.skillNames||[]),...(t.autoSkills||[]).map(x=>'匹配 · '+x.name)].map(x=>'<span class="chip">'+esc(x)+'</span>').join('')
 setHTML($('settings'),settings)
 renderQuotas(data.quotas)
 editor.maxLength=t.running?20000:40000
 $('send').title=t.running?'发送补充要求':'发送'
 $('send').setAttribute('aria-label',$('send').title)
 $('stop').hidden=!t.running
 $('hint').textContent=t.running?'补充将更新当前步骤':'Shift + Enter 换行'
 editor.placeholder=t.running?'补充要求，或纠正当前方向…':home?'描述任务，或粘贴要处理的内容…':'发消息给全群…'
 renderLab(w)
 feed(!!prev)
 jumpState()
 if(prev)viewAfter(prev,home)
}

function enableRoom(ready){
 for(const el of document.querySelectorAll('nav,main,aside'))el.inert=!ready
 shell.classList.toggle('loading',!ready)
}
enableRoom(false)
function connection(connected, message=''){
 shell.classList.toggle('offline',!connected)
 $('local').textContent=connected?'本地服务已连接':'服务未连接'
 if(message)$('status').textContent=message
}
async function sync(){
 clearTimeout(timer)
 const s=++seq
 try{
  const x=await api('state',{id:pendingRoom||id})
  if(s!==seq)return
  if(!x.groupVersion)throw Error('正在切换协作服务…')
  if(oldRevision&&x.uiRevision!==oldRevision&&!dialog.open&&sending.size===0){
   location.reload();return
  }
  connection(true)
  oldRevision=x.uiRevision;data=x
  applyAppearance(x.appearance)
  const change=t?.id!==x.current.id
  if(pendingRoom)activity=false
  pendingRoom=''
  t=x.current;id=t.id;sessionStorage.activeGroup=id
  if(change){
   editor.value=(reload?.id===id?reload.msg:drafts.get(id))??(t.researchConfig?.pending?t.researchConfig.topic:'')
   reload=null;activity=false;tasksOpen=false;sessionStorage.removeItem('Seow-reload-draft');sessionStorage.removeItem('tolunce-reload-draft')
  }
  try{
   render(change)
   if(shell.classList.contains('loading'))enableRoom(true)
   if(change)editor.focus()
  }catch(e){
   lastFeed=''
   $('status').textContent='界面显示异常，正在重试'
   console.error('Seow render', e)
  }
 }catch(e){
  if(s!==seq)return
  connection(false,e instanceof TypeError?'无法连接本地服务，正在重试':e.message)
  console.error(e)
 }finally{if(s===seq)timer=setTimeout(sync,t?.running?620:2200)}
}
// Each group owns its draft. Restore the right one after a page refresh too.
window.addEventListener('pagehide',()=>{
 if(t)sessionStorage.setItem('Seow-reload-draft',JSON.stringify({id:t.id,msg:editor.value,draft:Object.fromEntries(drafts)}))
})
function resize(){editor.style.height='auto';editor.style.height=Math.min(205,Math.max(66,editor.scrollHeight))+'px';drafts.set(id,editor.value)}
editor.oninput=resize
editor.oncompositionstart=()=>composing=true
editor.oncompositionend=()=>composing=false
editor.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing&&!composing&&e.keyCode!==229&&!e.shiftKey){e.preventDefault();if(!e.repeat)send()}}
async function send(){
 if(!t||shell.classList.contains('loading')||pendingRoom||t.id!==id||composing||sending.has(id))return
 const text=editor.value,g=id,pics=pictures.get(g)||[]
 if(t.groupFlow?.researchMode&&!t.running&&!text.trim())return note('请写下研究目标，或从科研设置选择项目。')
 if(t.running&&t.researchConfig?.local&&t.groupFlow?.researchMode)return note('本地运行结束后可调整参数。')
 if(!text.trim()&&!pics.length)return editor.focus()
 if(loadingImages.has(g))return note('图片正在读取，请稍候')
 if(pics.length&&t.running)return note('图片已保留，请在本轮结束后发送')
 activity=false;sending.add(g);editor.value='';resize();editor.focus()
 try{
  if(t.groupFlow?.researchMode&&!t.running){
   const prev=t.researchConfig
   const research=prev&&!prev.demo?{...prev,query:prev.pending?prev.query:''}:{toolchain:'stage'}
   research.agentMode=$('agentMode').value
   if(data.localOnly)Object.assign(research,{local:true,toolchain:'off'})
   await api('researchStart',{id:g,path:t.project||'',reuse:true,text,research,images:pics,vision:visionChoice.get(g)||'ocr'})
  }else await api(t.running?'steer':'send',{id:g,text,turn:t.turn,groupVersion:2,images:pics,vision:visionChoice.get(g)||'ocr'})
  pictures.delete(g)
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
 if(t&&!t.groupFlow?.researchMode&&groupName(t)==='新群聊'&&!t.running&&!t.project&&!t.messages.length&&!t.events.length&&!editor.value.trim()&&!pictures.get(t.id)?.length&&!t.skills.length&&!t.legacyProject&&t.adaptiveEligible){
  dismiss();activity=false;render();editor.focus();note('当前已是空白群聊');return
 }
 $('new').disabled=true
 const request=++navigation
 try{
  dismiss()
  const created=await api('new')
  if(request===navigation){pendingRoom=created;await sync()}
 }catch(e){error(e)}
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
 const g=t.id,o=await api('dispatchOptions')
 if(t.id!==g)return
 modal('项目与权限','<p>只允许读取所选项目里的文本文件。切换目录后，旧消息留在群里，不再发给成员。</p>'+
 (t.legacyProject?'<p>原目录 · '+esc(t.legacyProject)+'</p>':'')+
 '<div class="path" id="chosen"></div><div class="row"><button id="choose">选择文件夹</button><button id="unbind">解除绑定</button></div><label class="switch"><input type="checkbox" id="edit">允许修改 · 其他模型复核通过后写入并备份</label>'+adaptiveFields(o)+'<div class="saveRow"><button class="primary" id="bind">确定</button></div>')
 wireDispatch(o)
 function show(edit){$('chosen').textContent=path||'未选择项目';$('edit').checked=!!edit;$('edit').disabled=!path}
 show(t.allowEdits)
 $('choose').onclick=async()=>{try{let x=await api('choose');if(x&&$('chosen')){path=x;show(false)}}catch(e){error(e)}}
 $('unbind').onclick=()=>{path='';show(false)}
 $('bind').onclick=()=>{
  const adaptive=path&&$('autoDispatch')?.checked?{preset:$('dispatchBudget').value,chain:$('dispatchChain').value,profile:$('dispatchProfile').value,pair:o.profiles[$('dispatchProfile').value]}:null
  api('project',{id:g,path,adaptive,allowEdits:$('edit').checked,resume:!!(path&&t.legacyProject&&path.toLowerCase()===t.legacyProject.toLowerCase()&&confirm('将原群历史带入本项目？\n取消则从新上下文开始。'))}).then(()=>{dialog.close();sync()}).catch(error)
 }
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
$('project').onclick=()=>projectDialog().catch(error)
$('apis').onclick=openApiModels
document.addEventListener('click',e=>{
 const b=e.target.closest('button')
 if(!b)return
 if(b.id==='quotaRefresh'){refreshQuotas();return}
 if(b.dataset.id){if(dialog.open)dialog.close();dismiss();navigation++;pendingRoom=b.dataset.id;sync()}
 if(b.classList.contains('copy'))navigator.clipboard.writeText(b.dataset.copy!==undefined?t.messages[b.dataset.copy].text:b.previousElementSibling.textContent).then(()=>note('已复制')).catch(error)
 if(b.dataset.do==='skills')$('library').click()
 if(b.dataset.do==='project')projectDialog().catch(error)
 if(b.dataset.do==='flow')openWorkflows(b.dataset.stage)
 if(b.dataset.do==='labOptions')$('labOptions').click()
})
function roleOptions(role){
 const choices=[{id:'GPT',label:modelName('GPT')},{id:'DS',label:modelName('DS')},...data.models]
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
 modal('模型服务','<button id="openDispatch">智能分工配置 · 模型、技术路线与预算</button><div class="providerTabs">'+data.providers.map(p=>'<button data-provider="'+esc(p.id)+'">'+esc(p.label.split('（')[0])+'</button>').join('')+'</div>'+html)
 $('openDispatch').onclick=()=>editDispatch().catch(error)
 const tabs=[...document.querySelectorAll('[data-provider]')]
 for(const tab of tabs)tab.onclick=()=>{
  const changing=tabs.some(b=>b!==tab&&b.getAttribute('aria-pressed')==='true')
  for(const btn of tabs)btn.setAttribute('aria-pressed',String(btn===tab))
  for(const panel of document.querySelectorAll('[data-api]'))panel.hidden=panel.dataset.api!==tab.dataset.provider
  if(changing)enter(document.querySelector('.apiProvider:not([hidden])'),0,7,170)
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
