'use strict'
// Group actions use a captured id so a poll or group switch cannot change the target.
function recentGroups(items){
 const order=[...items].sort((a,b)=>Number(b.pinned)-Number(a.pinned))
 return order.map(x=>{
  const name=esc(x.research&&x.title==='新群聊'?'未命名课题':groupName(x)), extra=x.projectName||(!x.empty?'':(drafts.get(x.id)?.trim()||pictures.get(x.id)?.length?'草稿':'尚无消息'))
  const sub=extra?'<small>'+esc(extra)+'</small>':''
  const desc=name+' · '+esc(x.status)+' · '+new Date(x.time*1000).toLocaleString('zh-CN')
  return '<div class="groupRow'+(x.id===id?' current':'')+'"><button class="room'+(x.id===id?' active':'')+'" data-id="'+esc(x.id)+'" title="'+desc+'"'+(x.id===id?' aria-current="page"':'')+'>'+
   icon(x.pinned?'pin':x.research?'lab':'chat')+'<span>'+name+sub+'</span>'+(x.running?'<i class="signal" title="协作中"></i>':'')+
   '</button><button class="groupMore" aria-label="管理 '+name+'" title="群聊操作" aria-haspopup="dialog" data-group="'+esc(x.id)+'">'+icon('more')+'</button></div>'
 }).join('')
}
function manageRoom(x){
 const dis=x.running?' disabled':''
 modal('群聊操作','<div class="roomSummary"><b>'+esc(groupName(x))+'</b><small>'+esc(x.projectName||'未绑定项目')+' · '+esc(x.status)+' · '+new Date(x.time*1000).toLocaleString('zh-CN')+'</small></div>'+
 '<div class="roomActions"><button id="renameRoom"'+dis+'>'+icon('pen')+'重命名</button><button id="pinRoom"'+dis+'>'+icon('pin')+(x.pinned?'取消置顶':'置顶群聊')+'</button>'+
 '<button class="danger" id="deleteRoom"'+dis+'>'+icon('trash')+'删除群聊</button></div>'+
 (x.running?'<p>请等协作结束或先停止当前任务。</p>':'<p class="muted">删除后可从“最近删除”恢复。项目文件和备份不受影响。</p>'))
 $('renameRoom').onclick=()=>renameRoom(x)
 $('pinRoom').onclick=async()=>{try{await api('pinGroup',{id:x.id,pinned:!x.pinned});dialog.close();await sync()}catch(e){error(e)}}
 $('deleteRoom').onclick=async e=>{
  e.currentTarget.disabled=true
  try{
   const next=await api('deleteGroup',{id:x.id})
   if(id===x.id){navigation++;pendingRoom=next;activity=false}
   dialog.close();await sync()
   note('群聊已移到最近删除')
   clearTimeout(toastTimer)
   const undo=document.createElement('button');undo.textContent='撤销'
   undo.onclick=()=>restoreRoom(x.id).catch(error)
   $('toast').append(undo);toastTimer=setTimeout(()=>$('toast').hidden=true,6500)
  }catch(err){error(err)}
 }
}
async function restoreRoom(g){
 const restored=await api('restoreGroup',{id:g})
 $('toast').hidden=true;dialog.close();navigation++;pendingRoom=restored;activity=false;await sync()
}
async function deletedRooms(){
 const items=await api('deletedGroups')
 modal('最近删除','<p class="muted">群聊保留在本机，直到你选择彻底删除。恢复后不会自动重新执行任务。</p>'+
 (items.map((x,i)=>'<div class="trashRow"><div class="roomSummary"><b>'+esc(groupName(x))+'</b><small>'+new Date(x.time*1000).toLocaleString('zh-CN')+'</small></div>'+
 '<button data-restore="'+i+'">恢复</button><button class="danger" data-purge="'+i+'">彻底删除</button></div>').join('')||'<p>这里还没有删除的群聊。</p>'))
 for(const b of document.querySelectorAll('[data-restore]'))b.onclick=()=>restoreRoom(items[+b.dataset.restore].id).catch(error)
 for(const b of document.querySelectorAll('[data-purge]'))b.onclick=()=>{
  const x=items[+b.dataset.purge]
  modal('彻底删除此群聊？','<p>“'+esc(groupName(x))+'”的本地群聊记录将永久删除，无法撤销。不会清除项目、备份和独立长程档案。</p><div class="saveRow"><button id="keep">取消</button><button id="purge" class="destructive">确认彻底删除</button></div>')
  $('keep').focus();$('keep').onclick=()=>deletedRooms().catch(error)
  $('purge').onclick=async()=>{try{await api('purgeGroup',{id:x.id});drafts.delete(x.id);pictures.delete(x.id);await deletedRooms()}catch(e){error(e)}}
 }
}
$('trash').onclick=()=>deletedRooms().catch(error)
for(const event of ['click','contextmenu'])$('groups').addEventListener(event,e=>{
 const b=e.target.closest(event==='contextmenu'?'[data-id],[data-group]':'[data-group]')
 if(!b)return
 e.preventDefault()
 const x=data.tasks.find(x=>x.id===(b.dataset.group||b.dataset.id))
 if(x)manageRoom(x)
})
function dispatchPanel(x){
 const a=x.adaptive,d=x.dispatchInfo
 if(!a)return ''
 const s=d?.stats
 return '<section class="dispatchPanel"><h4>智能分工<button data-do="project">设置</button></h4><p>'+esc(a.pair.name)+'</p>'+
 (d?'<b>'+esc(d.kind+' · '+d.difficulty+' · '+d.label)+'</b><p>'+esc(d.chain)+'</p><small>'+esc(d.reason)+'</small>'+
 '<div class="dispatchUsage">请求 '+esc(s.calls)+' / '+esc(d.limit)+'　专家 '+esc(s.expertCalls)+' / '+esc(d.expertLimit)+'</div>'+
 '<small>'+esc(Object.entries(s.byModel).map(([k,v])=>k+' × '+v).join(' · '))+'</small>'+
 (s.reportedCalls?'<p>已回报 '+esc(s.reportedTokens)+' tokens（'+esc(s.reportedCalls)+' 次）</p>':''):'<small>发送任务后显示技术路线、负责人和请求次数。</small>')+'</section>'
}
function adaptiveFields(o){
 if(!t.adaptiveEligible)return '<p class="muted">当前工作流保留自定义节点。智能分工可在未改动的标准双人或 Agent Teams 模板中启用。</p>'
 const a=t.adaptive
 const choice=(obj,selected)=>Object.entries(obj).map(([k,v])=>'<option value="'+esc(k)+'"'+(k===selected?' selected':'')+'>'+esc(v.name||v)+'</option>').join('')
 return '<label class="switch"><input type="checkbox" id="autoDispatch"'+(a||!t.project?' checked':'')+'> 智能分工 · 按任务选择执行步骤</label>'+
 '<section id="dispatchForm"><label class="modelField">模型组合<select id="dispatchProfile">'+choice(o.profiles,a?.profile||o.defaultProfile)+'</select></label>'+
 '<div id="dispatchPair" class="muted"></div><button id="checkLocal">检查本机连接</button><small id="connResult" role="status"></small>'+
 '<label class="modelField">技术路线<select id="dispatchChain">'+choice({auto:'自动识别',...o.chains},a?.chain||'auto')+'</select></label>'+
 '<label class="modelField">调用预算<select id="dispatchBudget">'+choice(o.budgets,a?.preset||'balanced')+'</select></label>'+
 '<small>修改模型端口、角色、技术路线或上限，请打开「模型服务」中的分工配置。</small></section>'
}
function wireDispatch(o){
 if(!$('autoDispatch'))return
 function paint(){
  $('dispatchForm').hidden=!$('autoDispatch').checked
  const p=o.profiles[$('dispatchProfile').value], local=p.worker.startsWith('local:')
  $('dispatchPair').textContent='执行 '+p.worker+'　专家 '+p.expert+'。'+(local?'只连接本机服务，服务需自行启动。':'此组合会将相关任务和项目材料发送给所选服务。')
  $('checkLocal').hidden=!local;$('connResult').textContent=''
 }
 $('dispatchProfile').onchange=$('autoDispatch').onchange=paint
 $('checkLocal').onclick=async()=>{
  const target=$('connResult');target.textContent='正在检查…'
  try{target.textContent=(await api('checkLocal',{profile:$('dispatchProfile').value})).join('　')}catch(e){error(e)}
 }
 paint()
}
async function editDispatch(){
 const cfg=await api('dispatchConfig')
 modal('智能分工配置','<p class="muted">编辑本机 adaptive_dispatch.json。worker 负责执行，expert 负责重点判断和验收。local:端口:模型名 只连接本机。不要填入密钥。已有群的模型组合变化后需重新确认。</p>'+
 '<details><summary>预算和技术路线怎么填</summary><p>预算依次是名称、总请求上限、专家上限、任务卡上限和只读并发数。match 按顺序匹配关键词，stages 定义步骤。strategy 支持 auto 自动、team 组队、serial 串行、review 只读复核。</p></details>'+
 '<textarea aria-label="智能分工 JSON" id="dispatchJSON" spellcheck="false" rows="17"></textarea><div class="saveRow"><button id="saveDispatch" class="primary">校验并保存</button></div>')
 $('dispatchJSON').value=JSON.stringify(cfg,null,2)
 $('saveDispatch').onclick=async()=>{try{await api('dispatchSave',{config:JSON.parse($('dispatchJSON').value)});dialog.close();await sync();note('本机分工配置已保存')}catch(e){error(e)}}
}
const pictures=new Map(),visionChoice=new Map(),loadingImages=new Set()
$('previewRoute').onclick=async()=>{
 const g=id,text=editor.value.trim()
 if(!text){note('先在输入框描述任务，再预览分工');editor.focus();return}
 try{
  const r=await api('dispatchPreview',{id:g,text})
  if(id!==g||dialog.open)return
  const parts=[['模型组合',r.profileName],['技术路线',r.chain],['规划',r.planner||'本地规则'],['执行',r.worker],['验收',r.reviewer||'本轮不单独复核'],
   ['权限',r.write?'仅暂存，独立验收后写入':'本轮只读'],['预算',r.label+' · 最多 '+r.limit+' 次请求，其中专家最多 '+r.expertLimit+' 次'],
   ['项目线索',r.stack.join('、')||'待核实'],['候选文件',r.candidates.slice(0,6).join('、')||'无']]
  modal('分工预览 · 不消耗模型额度','<h4>'+esc(r.kind+' · '+r.difficulty)+'</h4><p>'+esc(r.reason)+'</p>'+
   parts.map(([k,v])=>'<div class="modelField"><small>'+k+'</small><span>'+esc(v)+'</span></div>').join('')+
   '<p class="muted">仅根据文字与文件名预估，未识图或读取文件内容。实际任务卡和消耗以执行结果为准。</p><div class="saveRow"><button id="backToDraft" class="primary">返回草稿</button></div>')
  $('backToDraft').onclick=()=>dialog.close()
 }catch(e){error(e)}
}
function drawPictures(){
 const items=pictures.get(id)||[],tray=$('pictureTray')
 tray.hidden=!items.length
 if(!items.length){setHTML(tray,'');return}
 const local=data.localOnly||t.adaptive?.pair?.worker?.startsWith('local:')
 const list=[['ocr','本机文字识别 · RapidOCR'],...(data.vision||[]).map(x=>[x,'本机视觉 · '+x.slice(6)])]
 if(!local)list.push(['GPT','GPT 视觉 · 云端'],...data.models.map(x=>[x.id,x.label+' · 需支持图片']))
 let role=visionChoice.get(id)
 if(!list.some(([key])=>key===role))role='ocr'
 visionChoice.set(id,role)
 const cloud=role!=='ocr'&&!role.startsWith('local:')
 const note=cloud?'原图将发给选定模型，其余成员仅收摘要。发送前请遮挡隐私。':(local?'图片和摘要只在本机处理。':'本机识图，仅将摘要交给本群模型。')
 const markup='<div class="thumbs">'+items.map((url,i)=>'<div class="thumb"><img src="'+url+'" alt="待发送图片 '+(i+1)+'"><button data-remove="'+i+'" aria-label="移除图片 '+(i+1)+'">'+icon('close')+'</button></div>').join('')+'</div>'+
 '<label class="visionPicker">识图<select aria-label="识图模型" id="visionSelect">'+list.map(([k,n])=>'<option value="'+esc(k)+'"'+(role===k?' selected':'')+'>'+esc(n)+'</option>').join('')+'</select></label>'+
 '<small>'+esc(note)+(t.running?' 本轮完成后可发送。':'')+'</small>'
 setHTML(tray,markup)
 $('visionSelect').onchange=e=>{visionChoice.set(id,e.target.value);drawPictures()}
}
async function addPictures(input){
 const g=id,items=pictures.get(g)||[],files=[...input]
 if(!g||!files.length||loadingImages.has(g)||sending.has(g))return
 if(files.length+items.length>4)return note('每轮最多 4 张图片')
 loadingImages.add(g)
 try{
  const urls=await Promise.all(files.map(file=>new Promise((resolve,reject)=>{
   if(!['image/png','image/webp','image/jpeg'].includes(file.type)||file.size>12e6)return reject(Error('请使用 12 MB 以内的 PNG、JPEG 或 WebP 图片'))
   const r=new FileReader();r.onload=()=>resolve(r.result);r.onerror=()=>reject(Error('无法读取图片'));r.readAsDataURL(file)
  })))
  const all=items.concat(urls)
  if(all.join('').length>16000000)throw Error('图片合计超过 12 MB，请分开发送')
  pictures.set(g,all)
  if(g===id){drawPictures();editor.focus()}
 }catch(e){error(e)}finally{loadingImages.delete(g)}
}
$('attach').onclick=()=>$('pictureFile').click()
$('pictureFile').onchange=e=>{addPictures(e.target.files);e.target.value=''}
document.addEventListener('paste',e=>{
 if(dialog.open||!t||activity||e.target.closest?.('input,textarea:not(#msg),[contenteditable=true]'))return
 const files=[...(e.clipboardData?.files||[])].filter(x=>x.type.startsWith('image/'))
 if(files.length){e.preventDefault();addPictures(files)}
})
$('pictureTray').onclick=e=>{
 const b=e.target.closest('[data-remove]')
 if(!b||sending.has(id))return
 pictures.get(id)?.splice(Number(b.dataset.remove),1)
 drawPictures();editor.focus()
}
const composeBox=document.querySelector('.compose')
composeBox.ondragover=e=>{if(e.dataTransfer.types.includes('Files'))e.preventDefault()}
composeBox.ondrop=e=>{if(e.dataTransfer.files.length){e.preventDefault();addPictures(e.dataTransfer.files)}}
