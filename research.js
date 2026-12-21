'use strict'
const labSteps=['资料与检索','实验与图表','立项','文献精读','实验设计','结果解读','成稿','复核','归档']
const labFiles={'paper.md':'文稿','figure.png':'图表','results.csv':'结果表','protocol.md':'实验方案','literature.md':'文献综述','evidence.md':'文献证据','review.md':'审稿意见','manifest.json':'复现记录'}
const stageNames={scope:'立项',literature:'文献',design:'实验',analysis:'分析与绘图',paper:'论文',review:'复核'}
function labSkillsUsed(r){
 const stages=Object.entries(r.skills||{}).filter(([,items])=>items.length)
 if(!stages.length)return ''
 return '<details class="labUsed"><summary>本轮匹配技能 · '+stages.reduce((n,[,items])=>n+items.length,0)+'</summary>'+
 stages.map(([k,items])=>'<div><b>'+esc(stageNames[k])+'</b> '+items.map(esc).join(' · ')+'</div>').join('')+'</details>'
}
async function labSkillPicker(current,reuse,selected){
 const container=$('labMethods')
 const info=await api('researchSkills',{id:current,reuse})
 if(container!==$('labMethods'))return
 const stages=info.stages,items=info.items
 const repos=[...new Set(items.map(i=>i.repo))].sort()
 for(const key of selected)if(!items.some(i=>i.id===key))selected.delete(key)
 $('labStage').innerHTML='<option value="">全部阶段</option>'+Object.entries(stages).map(([k,v])=>'<option value="'+esc(k)+'">'+esc(v)+' · '+items.filter(i=>i.stage===k).length+'</option>').join('')
 $('labRepo').innerHTML=labOptions(repos,'全部来源')
 function paint(){
  const q=$('labFilter').value.trim().toLowerCase(),stage=$('labStage').value,repo=$('labRepo').value
  const matches=items.filter(i=>(!stage||i.stage===stage)&&(!repo||i.repo===repo)&&
   [i.label,i.name,i.repo,i.desc,stages[i.stage]].join(' ').toLowerCase().includes(q))
  $('labTotal').textContent=items.length+' 项 · '+repos.length+' 个来源 · 优先 '+selected.size+' 项'
  $('labChosen').innerHTML=items.filter(i=>selected.has(i.id)).map(i=>'<button data-unpin="'+esc(i.id)+'">'+esc(i.name)+' ×</button>').join('')
  $('labHits').innerHTML=matches.map(i=>'<label><input type="checkbox" data-pin="'+esc(i.id)+'" '+(selected.has(i.id)?'checked':'')+'><span>'+
   '<b>'+esc(i.name)+'</b><small>'+esc(i.label)+' · '+esc(i.repo)+(i.stars?' · ★ '+esc(i.stars):'')+'</small></span></label>').join('')||'<small>本群没有匹配的技能。</small>'
 }
 $('labHits').onchange=e=>{
  const sid=e.target.dataset.pin,item=items.find(i=>i.id===sid)
  if(!item)return
  if(e.target.checked&&items.filter(i=>i.stage===item.stage&&selected.has(i.id)).length>=3){
   e.target.checked=false;return note(stages[item.stage]+'阶段已有 3 项优先技能，请先移除一项。')
  }
  if(e.target.checked)selected.add(sid);else selected.delete(sid)
  $('warning').textContent='';paint()
 }
 $('labChosen').onclick=e=>{selected.delete(e.target.dataset.unpin);paint()}
 $('labStage').onchange=$('labRepo').onchange=$('labFilter').oninput=paint
 paint()
}
function renderLab(flow){
 const active=!!flow.researchMode
 $('labQuick').hidden=!active||t.running
 $('research').classList.toggle('labCurrent',active)
 if(active&&!t.running){
  editor.placeholder='写下研究问题或补充要求，发送前可确认数据、文献与模型…'
  $('send').title='确认研究设置'
  $('send').setAttribute('aria-label',$('send').title)
  $('hint').textContent=''
 }
}
function labCard(r){
 const busy=r.status==='进行中'&&t.running
 const done=r.status==='进行中'&&!busy?'已中断':r.status
 const tabs=Object.keys(labFiles).filter(k=>r.files.includes(k))
 const tag=(r.demo?'模拟数据 · ':'')+(r.n?r.n+' 条有效记录':busy?'准备资料':'研究方案')
 return '<section class="labCard"><div class="row">'+icon('lab')+'<b>科研工作站</b><span class="grow"></span><span class="labTag">'+esc(busy?labSteps[r.stage]:done)+'</span></div>'+
 '<div class="labStats">'+esc(tag)+'<i></i>'+r.refs+' 条文献<i></i>'+(r.local?'本地处理':'模型协作')+'</div>'+
 (busy?'<progress max="9" value="'+(r.stage+1)+'"></progress>':'')+
 (r.summary?'<p>'+esc(r.headline||r.summary.split('\n').slice(0,2).join(' '))+'</p>':'')+
 '<small>'+esc(r.notes.join(' '))+'</small>'+
 labSkillsUsed(r)+
 (r.issues?.length?'<p class="labAlert">'+esc(r.issues.join(' '))+'</p>':'')+
 (tabs.length?'<div class="row labActions"><button class="primary" data-report="'+r.id+'">查看成果</button><button data-reveal="'+r.id+'">'+icon('folder')+'打开目录</button><small>'+r.files.length+' 个文件</small></div>':'')+'</section>'
}
async function labPreview(key){
 const current=id, r=t.researchRuns.find(x=>x.id===key)
 const files=Object.keys(labFiles).filter(k=>r.files.includes(k))
 modal(r.demo?'研究成果 · 模拟数据':'研究成果','<div class="row labTabs">'+files.map(k=>'<button data-preview="'+k+'">'+labFiles[k]+'</button>').join('')+
 '<span class="grow"></span><button data-reveal="'+key+'">'+icon('folder')+'打开目录</button></div><div id="labView"></div>')
 dialog.classList.add('labDialog')
 const view=$('labView')
 async function display(file){
  view.dataset.file=file
  view.textContent='正在读取…'
  for(const b of dialog.querySelectorAll('[data-preview]'))b.setAttribute('aria-pressed',String(b.dataset.preview===file))
  try{
   const result=await api('researchView',{id:current,run:key,file})
   if(view.dataset.file!==file)return
   if(file==='figure.png')view.innerHTML='<img alt="本轮计算图表" src="'+esc(result)+'"><p>'+esc(r.summary)+'</p>'
   else if(file.endsWith('.md'))view.innerHTML='<div class="prose">'+richText(result)+'</div>'
   else {view.innerHTML='<pre></pre>';view.firstChild.textContent=result}
  }catch(e){view.textContent=e.message}
 }
 for(const b of dialog.querySelectorAll('[data-preview]'))b.onclick=()=>display(b.dataset.preview)
 await display(files[0])
}
document.addEventListener('click',e=>{
 const b=e.target.closest('button')
 if(b?.dataset.report)labPreview(b.dataset.report).catch(error)
 if(b?.dataset.reveal)api('researchView',{run:b.dataset.reveal,file:'open'}).catch(error)
})
function labOptions(values,placeholder=''){
 return (placeholder?'<option value="">'+esc(placeholder)+'</option>':'')+values.map(s=>'<option value="'+esc(s)+'">'+esc(s)+'</option>').join('')
}
function openLab(reuse=false, draft=''){
 const current=id, prev=reuse?t.researchConfig||{}:{}, priorPath=t.project||''
 let path=priorPath, revision=0, loading=false
 const preferred=new Set(prev.preferred||[])
 modal(reuse?'研究设置':'科研工作站',
 '<div class="labIntro"><div><h2>从课题到论文</h2><span>检索文献　→　设计实验　→　分析绘图　→　写作与复核</span></div><button id="labDemo">运行本地示例</button></div>'+
 '<div class="labForm">'+
 '<label class="labWide">研究问题<textarea rows="2" maxlength="40000" id="labTopic" placeholder="例如，比较两种涂层的耐磨性，写出实验方案并根据实测数据作图。"></textarea></label>'+
 '<div class="labWide"><div class="row"><b>项目资料</b><small id="labPath" class="grow"></small><button id="labPick">'+icon('folder')+'选择文件夹</button><button id="labClear">移除</button></div>'+
 '<small id="labInfo">可只填写课题。没有数据时生成研究计划。</small></div>'+
 '<label class="labSource">项目说明<select id="labBrief"></select></label>'+
 '<label class="labSource">数据表<select id="labTable"></select></label>'+
 '<div id="labParams" class="labWide" hidden><label>分析方法<select id="labMethod"><option value="describe">描述统计与分布</option><option value="groups">分组比较与箱线图</option><option value="benchmark">线性回归与基线对照</option></select></label>'+
 '<label id="labXWrap"><span id="labXTitle">预测变量</span><select id="labX"></select></label><label>结果变量<select id="labY"></select></label><small id="labMethodNote"></small></div>'+
 '<details id="labPapers" class="labWide" hidden><summary>选择 PDF 文献 <small id="labCount"></small></summary><div id="labChecks"></div></details>'+
 '<div class="labWide"><div class="row"><label class="grow" for="labQuery">公开文献检索词 <small>选填</small></label><button id="labFromTopic">填入课题</button></div><input id="labQuery" maxlength="180" placeholder="建议使用英文关键词，留空不联网检索"></div>'+
 '<small class="labWide labPrivacy">仅检索词会发给 Crossref、arXiv 和 Europe PMC。仅选中的 PDF 和项目说明会提取文字。</small>'+
 '<label class="labWide">处理方式<select id="labMode"><option value="team">模型协作 · 综述、实验方案、论文与审稿</option><option value="local">本地处理 · 统计、图表、资料与报告，不调用模型</option></select></label>'+
 '<small id="labDisclosure" class="labWide labPrivacy"></small>'+
 '<details id="labMethods" class="labWide"><summary>科研技能 <small id="labTotal">读取本机技能库…</small></summary>'+
 '<div class="labTools"><input type="search" id="labFilter" placeholder="搜用途、技能或项目" aria-label="搜索科研技能"><select id="labStage" aria-label="选择科研阶段"></select><select id="labRepo" aria-label="选择技能来源"></select></div>'+
 '<small>每阶段按课题自动匹配，勾选可指定优先项。这里只加载方法说明，不运行外部脚本。星标为收录时约数。</small>'+
 '<div id="labChosen"></div><div id="labHits"></div></details></div>'+
 '<div class="row labBottom"><small class="grow" id="labDestination"></small><button id="labStart" class="primary">开始研究 '+icon('arrow')+'</button></div>')
 dialog.classList.add('labDialog')
 const topic=$('labTopic'), go=$('labStart'), demo=$('labDemo'), table=$('labTable'), brief=$('labBrief'), method=$('labMethod'), x=$('labX'), y=$('labY'), checks=$('labChecks')
 const live=()=>dialog.open&&$('labTopic')===topic
 topic.value=draft.trim()||prev.topic||''
 $('labQuery').value=prev.query||''
 $('labFromTopic').onclick=()=>{
  if(!topic.value.trim())return note('请先填写研究问题。')
  $('labQuery').value=topic.value.trim().split('\n')[0].slice(0,180)
  $('labQuery').focus()
 }
 $('labMode').value=(prev.local||data.localOnly)?'local':'team'
 if(data.localOnly){
  $('labMode').disabled=true
  $('labQuery').value=''
  $('labQuery').placeholder='纯本地模式不联网'
  $('labQuery').disabled=true
  $('labFromTopic').hidden=true
 }
 function status(){
  const same=reuse&&path===priorPath
  const count=reuse?pictures.get(current)?.length:0
  $('labDestination').textContent=(same?'本群新建一轮':'新建独立科研群')+' · 原文件只读'+(count?' · 含 '+count+' 张图片':'')
  $('labDisclosure').textContent=$('labMode').value==='team'?'本群模型会收到研究问题、已选材料节选、统计摘要和相关群历史。协作会使用模型额度。':data.localOnly?'离线分析，不调用模型。':'不向模型发送资料。填写公开检索词后，仍会向文献平台发送该词。'
  $('labMethods').hidden=$('labMode').value!=='team'
  $('labPath').textContent=path?path.split(/[\\/]/).pop():'未选择'
  $('labPath').title=path
  $('labClear').hidden=!path
  $('labPick').disabled=$('labClear').disabled=loading
  demo.disabled=method.disabled=x.disabled=y.disabled=loading
  go.disabled=loading
 }
 function params(){
  $('labParams').hidden=!table.value
  $('labXWrap').hidden=method.value==='describe'
  $('labXTitle').textContent=method.value==='groups'?'分组变量':'预测变量'
  $('labMethodNote').textContent={describe:'显示均值、中位数、标准差、直方图与经验累积分布。',groups:'支持 2 至 12 组。绘制全部有效观测和中位数，不推断因果。',benchmark:'至少 10 条独立样本。随机五折验证，对比均值基线与线性模型的折外误差。'}[method.value]
 }
 async function columns(restore=false){
  const rev=++revision
  loading=!!table.value;status();params()
  if(!loading)return
  $('warning').textContent=''
  x.innerHTML=y.innerHTML=''
  try{
   const result=await api('researchColumns',{id:current,path,table:table.value})
   if(!live()||revision!==rev)return
   x.innerHTML=y.innerHTML=labOptions(result.names)
   y.value=(restore&&prev.y)||result.numeric.at(-1)||result.names.at(-1)
   x.value=(restore&&prev.x)||result.names.find(v=>v!==y.value)||result.names[0]
   method.value=restore&&prev.method?prev.method:'describe'
  }catch(e){
   if(live()&&revision===rev){table.value='';error(e)}
  }finally{if(live()&&revision===rev){loading=false;status();params()}}
 }
 async function files(restore=false){
  const rev=++revision
  loading=true;status()
  $('warning').textContent=''
  for(const el of dialog.querySelectorAll('.labSource'))el.hidden=true
  $('labPapers').hidden=$('labParams').hidden=true
  table.innerHTML=brief.innerHTML=checks.innerHTML=''
  $('labInfo').textContent=path?'正在读取项目文件列表…':'可只填写课题。没有数据时生成研究计划。'
  try{
   if(!path)return
   const f=await api('researchFiles',{id:current,path})
   if(!live()||revision!==rev)return
   $('labInfo').textContent=f.skipped?'部分文件超出范围或扫描上限。请使用具体子目录，单文件不超过 16 MB。':'支持 CSV、TSV、XLSX 首张表、PDF 和 UTF-8 项目说明。'
   for(const el of dialog.querySelectorAll('.labSource'))el.hidden=false
   table.innerHTML=labOptions(f.tables,'无数据 · 仅做方案')
   brief.innerHTML=labOptions(f.briefs,'不使用项目说明')
   if(restore&&f.briefs.includes(prev.brief))brief.value=prev.brief
   else if(!restore&&f.briefs.some(s=>/^readme\.md$/i.test(s)))brief.value=f.briefs.find(s=>/^readme\.md$/i.test(s))
   if(restore&&f.tables.includes(prev.table))table.value=prev.table
   else if(!restore&&f.tables.length===1)table.value=f.tables[0]
   $('labPapers').hidden=!f.papers.length
   checks.innerHTML=f.papers.map(s=>'<label><input type="checkbox" value="'+esc(s)+'" '+(restore&&prev.papers?.includes(s)?'checked':'')+'>'+esc(s)+'</label>').join('')
   checks.onchange()
   await columns(restore)
  }catch(e){if(live()){path='';error(e);$('labInfo').textContent='请重新选择项目。'}}
  finally{if(live()&&revision===rev){loading=false;status()}}
 }
 checks.onchange=()=>$('labCount').textContent='已选 '+checks.querySelectorAll(':checked').length+' / 5'
 $('labPick').onclick=async()=>{
  try{
   const selected=await api('choose',{id:current})
   if(selected&&live()){path=selected;await files()}
  }catch(e){error(e)}
 }
 $('labClear').onclick=()=>{path='';files()}
 $('labMode').onchange=status
 table.onchange=()=>columns()
 method.onchange=params
 async function start(isDemo){
  if(loading||go.disabled)return
  const local=isDemo||$('labMode').value==='local'
  const text=isDemo?'模拟数据上的一元回归与均值基线比较':topic.value.trim()
  if(!isDemo&&!path&&!text){topic.focus();return note('请填写课题或选择项目文件夹。')}
  const research=isDemo?{local:true,demo:true}:{local,query:$('labQuery').value.trim(),brief:brief.value,table:table.value,method:method.value,x:x.value,y:y.value,papers:[...checks.querySelectorAll(':checked')].map(box=>box.value)}
  go.disabled=demo.disabled=true
  try{
   if(!local)research.preferred=[...preferred]
   const images=reuse&&!isDemo?pictures.get(current)||[]:[]
   if(images.length&&path!==priorPath)throw Error('换项目时请先移除原群的图片。')
   if(images.length&&local)throw Error('本地处理不发送图片，请移除图片或选择模型协作。')
   const target=await api('researchStart',{id:current,path:isDemo?'':path,reuse:reuse&&!isDemo,text,research,images,vision:visionChoice.get(current)||'ocr'})
   if(!live())return
   if(reuse&&!isDemo&&target===current){pictures.delete(current);editor.value='';resize()}
   dialog.close();activity=false;navigation++;pendingRoom=target;lastFeed='';await sync()
   scrollBox.scrollTop=scrollBox.scrollHeight
  }catch(e){error(e);go.disabled=demo.disabled=false}
 }
 go.onclick=()=>start(false)
 demo.onclick=()=>start(true)
 files(reuse)
 labSkillPicker(current,reuse,preferred).catch(e=>{if(live())$('labTotal').textContent=e.message})
 topic.focus()
}
$('research').onclick=()=>openLab()
$('labQuick').onclick=()=>openLab(true,editor.value)
