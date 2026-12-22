'use strict'
const settingLabel=x=>x==='auto'?'自动':(EFFORT_LABEL[x]||x)
const uiLang='zh',confirmAction=async(a,b)=>confirm(a+'？\n'+b)
let wfList=[],wfDraft=null,wfSel=null,wfTab='advanced',wfNotice='',wfBusy=false,wfNatural=''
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
function wfEffortOptions(role,value){const list=role==='GPT'?WF_GPT_EFFORTS:role==='DS'?WF_DS_EFFORTS:['auto'];const v=list.includes(value)?value:'auto';return list.map(x=>'<option value="'+x+'"'+(x===v?' selected':'')+'>'+esc(settingLabel(x))+'</option>').join('')}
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
   const above=by<ay,x1=ax+88,y1=ay+(above?0:62),x2=bx+88,y2=by+(above?62:0),dy=(above?-1:1)*Math.max(24,Math.abs(y2-y1)/2)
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
 let h='<div class="wfInspector" data-selected="'+esc(n.id)+'"><div class="row"><b>节点配置</b><span class="chip">'+esc(WF_KIND_LABEL[n.type]||n.type)+'</span></div>'
 h+='<label>标题<input data-wf-field="title" value="'+esc(n.title||n.id)+'"></label>'
 if(n.type==='agent'){
  h+='<label>模型<select data-wf-field="role">'+roleOptions(n.role)+'</select></label>'
  h+='<label>思考深度<select data-wf-field="effort">'+wfEffortOptions(n.role||'DS',n.effort||'auto')+'</select></label>'
  h+='<label>成员指令<textarea rows="4" data-wf-field="prompt">'+esc(n.prompt||'')+'</textarea></label>'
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
 const lastTab=document.querySelector('.wfTabbar .selected')?.dataset.v
 const lastFlow=document.querySelector('.wfItem.sel')?.dataset.v||''
 const previous=document.querySelector('.wfCanvasWrap')
 const prevScroll=previous&&[previous.scrollLeft,previous.scrollTop]
 const stepY=document.querySelector('.wfSteps')?.scrollTop||0
 const linksOpen=document.querySelector('.wfLinks')?.open
 const side=document.querySelector('.wfInspector')
 const prevNode=side?.dataset.selected,sideY=side?.scrollTop
 const listX=document.querySelector('.wfList')?.scrollLeft||0
 const listY=document.querySelector('.wfSide')?.scrollTop||0
 const mainY=document.querySelector('.wfMain')?.scrollTop||0
 const list=wfList.map(w=>'<button class="wfItem '+(w.id===wfDraft.id?'sel ':'')+(w.tier==='simple'?'simple':'advanced')+'" data-a="wfPick" data-v="'+esc(w.id)+'"><b>'+esc(w.name||'未命名')+(w.isDefault?'<span class="wfDefault">默认</span>':'')+'</b><small>'+esc(w.tier==='simple'?'文字描述':'流程图')+' · '+(w.nodes||[]).length+' 个节点'+(w.longHorizon?' · 长程':'')+'</small></button>').join('')
 let main=''
 if(wfTab==='natural'){
  main='<div class="wfNaturalPane"><label class="muted">分工和复核规则</label>'+
   '<textarea id="wfNatural" rows="7" placeholder="例如，DS 整理材料，GPT 复核。需要修改时退回 DS，最多三轮。">'+esc(wfNatural||'')+'</textarea>'+
   '<div class="row"><button class="primary" data-a="wfCompose" '+(wfBusy?'disabled':'')+'>'+(wfBusy?'正在生成…':'用 GPT 生成流程图')+'</button><span class="muted">生成后可编辑节点。</span></div>'+
   '</div>'
 }else{
  const steps=wfDraft.nodes.map(n=>'<button data-a="wfStep" data-v="'+esc(n.id)+'" aria-pressed="'+(n.id===wfSel)+'"><b>'+esc(n.title||n.id)+'</b><small>'+esc(n.role?modelName(n.role):WF_KIND_LABEL[n.type])+'</small></button>').join('')
  const nodes=wfDraft.nodes.map(n=>'<div role="button" tabindex="0" class="wfNode '+n.type+(n.id===wfSel?' sel':'')+'" data-wf-node="'+esc(n.id)+'" title="拖动改位置，点击选中" style="left:'+Number(n.x||0)+'px;top:'+Number(n.y||0)+'px"><span class="wfKind">'+esc(WF_KIND_LABEL[n.type]||n.type)+'</span><b>'+esc(n.title||n.id)+'</b><small>'+esc(n.type==='agent'?((n.teamRole?n.teamRole+' · ':'')+(n.role||'DS')+' · '+settingLabel(n.effort)):(n.type==='gate'?'PASS / REVISE':n.type==='parallel'?'并行运行 reviewer':'流程终点'))+'</small></div>').join('')
  const edgeList=wfDraft.edges.length?wfDraft.edges.map((e,i)=>'<span class="wfEdgeChip">'+esc(wfNodeName(e.from))+' → '+esc(wfNodeName(e.to))+'<select data-wf-edge="'+i+'" title="连线条件"><option value="always"'+(e.when==='always'?' selected':'')+'>总是</option><option value="pass"'+(e.when==='pass'?' selected':'')+'>PASS</option><option value="fail"'+(e.when==='fail'?' selected':'')+'>需修改</option></select><button data-a="wfDelEdge" data-v="'+i+'" title="删除连线">×</button></span>').join(''):'<span class="muted">暂无连线</span>'
  main='<div class="wfMetaRow"><label>名称<input id="wfName" data-wf-meta="name" value="'+esc(wfDraft.name||'')+'"></label><label class="grow">说明<input data-wf-meta="description" value="'+esc(wfDraft.description||'')+'"></label></div>'+
   '<div class="wfEdit"><div class="wfSteps">'+steps+'</div><div class="wfCanvasWrap"><div class="wfCanvas" id="wfCanvas" style="width:760px;height:420px"><svg id="wfEdges" width="760" height="420" aria-hidden="true">'+wfEdgeMarkup()+'</svg>'+nodes+'</div><small class="muted">拖动节点可调整位置</small></div>'+wfInspectorHTML()+'</div>'+
   '<div class="wfSettingsRow"><label>最大复核轮次<input type="number" min="1" max="8" data-wf-meta="max_rounds" value="'+esc(wfDraft.max_rounds||3)+'"></label><label>最多执行节点数<input type="number" min="1" max="40" data-wf-meta="max_steps" value="'+esc(wfDraft.max_steps||16)+'"></label><label class="wfLhToggle" title="原始产出落盘、锚定摘要按增量压缩、验收账本与跨会话记忆"><input type="checkbox" data-wf-meta="longHorizon" '+(wfDraft.longHorizon?'checked':'')+'>长程上下文</label><details class="wfLinks"><summary>编辑连线 · '+wfDraft.edges.length+'</summary><div class="wfEdgeList">'+edgeList+'</div></details></div>'+
   '<div class="row wfActions"><button data-a="wfAddAgent">＋ 成员</button><button data-a="wfAddGate">＋ 判断</button><button data-a="wfAddEnd">＋ 结束</button><span class="grow"></span><button class="primary" data-a="wfSave" '+(wfBusy?'disabled':'')+'>保存</button></div>'
 }
 const isDefault=!!wfList.find(w=>w.id===wfDraft.id&&w.isDefault)
 $('modal').innerHTML='<div class="wfWrap '+(wfTab==='steps'?'stepMode':'')+'"><div class="wfSide"><div class="row"><b>我的工作流</b><button data-a="wfNew">＋ 新建</button></div><div class="wfList">'+(list||'<span class="muted">暂无工作流</span>')+'</div></div><div class="wfMain"><div class="wfHead"><div class="wfTabbar"><button data-a="wfTab" data-v="steps" class="'+(wfTab==='steps'?'selected':'')+'">节点列表</button><button data-a="wfTab" data-v="natural"  class="'+(wfTab==='natural'?'selected':'')+'">文字描述</button><button data-a="wfTab" data-v="advanced" class="'+(wfTab==='advanced'?'selected':'')+'">流程图</button></div><span class="grow"></span><button data-a="wfDefault" '+(isDefault?'disabled':'')+' title="新建群聊默认使用此工作流，不影响已有群聊">'+(isDefault?'✓ 默认工作流':'设为默认')+'</button>'+(wfDraft.id?'<button data-a="wfDelete" title="删除此工作流">删除</button>':'')+'<button class="primary" data-a="wfUse" '+(wfBusy?'disabled':'')+'>保存并用于本群</button></div><div class="wfNotice" role="status">'+esc(wfNotice||'')+'</div>'+main+'<div class="warning" style="color:#c45039"></div></div></div>'
 wireWfCanvas()
 document.querySelector('.wfList').scrollLeft=listX
 document.querySelector('.wfSide').scrollTop=listY
 document.querySelector('.wfMain').scrollTop=mainY
 if(prevNode===wfSel&&side&&document.querySelector('.wfInspector'))document.querySelector('.wfInspector').scrollTop=sideY
 const wrap=document.querySelector('.wfCanvasWrap')
 if(wrap&&prevScroll){wrap.scrollLeft=prevScroll[0];wrap.scrollTop=prevScroll[1]}
 if(wrap){
  document.querySelector('.wfSteps').scrollTop=stepY
  document.querySelector('.wfLinks').open=!!linksOpen
 }
 const ds=document.createElement('select')
 ds.title="群内 DeepSeek 型号"
 ds.innerHTML=Object.entries(data.dsModels).map(([k,v])=>'<option value="'+esc(k)+'">'+esc(v)+'</option>').join('')
 ds.value=wfDS;ds.onchange=()=>wfDS=ds.value
 document.querySelector('.wfHead').prepend(ds)
 $('close').disabled=wfBusy
 if(wfBusy)document.querySelector('.wfWrap').inert=true
 if(lastTab){
  if(lastFlow!==wfDraft.id)enter(document.querySelector('.wfMain'),0,10,230)
  else if(lastTab!==wfTab){
   const tabs=['steps','natural','advanced']
   enter(document.querySelector('.wfEdit,.wfNaturalPane'),Math.sign(tabs.indexOf(wfTab)-tabs.indexOf(lastTab))*14,0)
  }else if(prevNode!==wfSel)enter(document.querySelector('.wfInspector'),8,0,170)
 }
}
function wireWfCanvas(){
 const canvas=$('wfCanvas');if(!canvas)return
 canvas.querySelectorAll('.wfNode').forEach(el=>{
  const node=wfDraft.nodes.find(n=>n.id===el.dataset.wfNode);if(!node)return
  el.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();wfSel=node.id;paintWorkflow();document.querySelector('.wfInspector input')?.focus()}}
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
  wfDraft=wfClone(saved);wfList=(await api('workflows')).filter(w=>!w.researchMode&&w.id!=='builtin-research');wfSel=(wfDraft.nodes||[]).some(n=>n.id===wfSel)?wfSel:wfDraft.start
  wfBusy=false;wfNotice='已保存：'+wfDraft.name;paintWorkflow();return true
 }catch(e){wfBusy=false;wfNotice='保存失败：'+(e.message||e);paintWorkflow();return false}
}
async function wfAction(a,v,el){
 if(wfBusy)return
 if(a==='wfNew'){wfDraft=wfFresh();wfSel=wfDraft.start;wfTab=compact.matches?'steps':'advanced';wfNatural='';wfNotice='未保存';paintWorkflow();return}
 if(a==='wfPick'){const w=wfList.find(x=>x.id===v);if(!w)return;wfDraft=wfClone(w);wfSel=wfDraft.start||(wfDraft.nodes[0]||{}).id||null;wfTab=compact.matches?'steps':'advanced';wfNatural=w.description||'';wfNotice='';paintWorkflow();document.querySelector('.wfCanvasWrap')?.scrollTo(0,0);return}
 if(a==='wfStep'){wfSel=v;paintWorkflow();return}
 if(a==='wfTab'){wfTab=v;if(wfTab==='advanced'&&!wfSel)wfSel=wfDraft.start||(wfDraft.nodes[0]||{}).id;wfNotice='';paintWorkflow();return}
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
  dialog.close();await sync();note('已选择工作流：'+wfDraft.name);$('msg').focus();return
 }
 if(a==='wfDefault'){
  if(!(await wfSaveCurrent()))return
  try{await api('workflowSetDefault',{workflowId:wfDraft.id});wfList=(await api('workflows')).filter(w=>!w.researchMode&&w.id!=='builtin-research');wfNotice='已设为默认：之后新建的群聊将使用「'+wfDraft.name+'」';paintWorkflow()}catch(e){wfNotice='设置默认失败：'+(e.message||e);paintWorkflow()}
  return
 }
 if(a==='wfDelete'){
  if(!wfDraft.id||!await confirmAction('删除工作流',wfDraft.name+'\n'+(uiLang==='en'?'Existing chats will be kept.':'已有的对话记录会保留。'),'删除',true))return
  try{await api('workflowDelete',{workflowId:wfDraft.id});wfList=(await api('workflows')).filter(w=>!w.researchMode&&w.id!=='builtin-research');wfDraft=wfList.length?wfClone(wfList[0]):wfFresh();wfSel=wfDraft.start||null;wfTab=compact.matches?'steps':'advanced';wfNatural=wfDraft.description||'';wfNotice='已删除';paintWorkflow()}catch(e){wfNotice='删除失败：'+(e.message||e);paintWorkflow()}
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
async function openWorkflows(stage){
 if(t.groupFlow?.researchMode)return openLabTeam(typeof stage==='string'?stage:'')
 wfNotice='';wfBusy=false
 try{wfList=(await api('workflows')).filter(w=>!w.researchMode&&w.id!=='builtin-research')}catch(e){return note(e.message||String(e))}
 wfDraft=wfClone(t.groupFlow);wfDS=t.dsModel||'deepseek-flash'
 wfTab=compact.matches?'steps':'advanced';wfSel=wfDraft.start||(wfDraft.nodes[0]||{}).id||null;wfNatural=wfDraft.tier==='simple'?(wfDraft.description||''):''
 modal('工作流','');dialog.classList.add('wfDialog');paintWorkflow()
}
$('workflows').onclick=openWorkflows
