'use strict'
const labSteps=['资料与检索','实验与图表','立项','文献精读','实验设计','结果解读','成稿','复核','归档']
const labFiles={'paper.md':'文稿','figure.png':'图表','results.csv':'结果表','protocol.md':'实验方案','literature.md':'文献综述','evidence.md':'文献证据','review.md':'审稿意见','toolchain.md':'工具链','agents.json':'代理记录','requirements.txt':'工作环境','manifest.json':'复现记录'}
const stageNames={scope:'立项',literature:'文献',design:'实验',analysis:'分析与绘图',paper:'论文',review:'复核'}
const labToolHelp={
 stage:'分阶段工具链：全程可读材料与技能；文献阶段可检索并登记 [R#]；设计和分析阶段可剖析数据、运行 Python/PowerShell；写作可写 work/；复核可读源数据独立复算。',
 full:'全程工具链：每个科研阶段都可读取、检索、剖析、运行 Python/PowerShell 并写 work/。适合需要跨阶段取证的探索性任务，步骤和额度消耗会更多。',
 readonly:'只读核验：只开放材料读取、文献检索、技能加载和数据列剖析，不执行代码、不写工作区。',
 off:'仅技能说明：保留纯提示词模式，不真正执行工具调用。'
}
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
   '<b>'+esc(i.name)+'</b><small>'+esc(i.label)+' · '+esc(i.repo)+(i.stars?' · ★ '+esc(i.stars):'')+'</small>'+
   (i.desc?'<small class="labSkillDesc">'+esc(i.desc)+'</small>':'')+'</span></label>').join('')||'<small>本群没有匹配的技能。</small>'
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
 shell.classList.toggle('labSpace',active)
 $('listCaption').textContent=active?'科研项目':'最近群聊'
 editor.setAttribute('aria-label',active?'研究目标':'群消息')
 $('title').title=active?'重命名课题':'修改群名'
 $('flowMenu').textContent=active?'科研分工':'工作流'
 $('paneTitle').textContent=$('info').title=$('info').querySelector('span').textContent=active?'科研团队':'群详情'
 $('research').classList.toggle('labCurrent',active)
 if(!active){sessionStorage.lastChat=id;return}
 sessionStorage.lastResearch=id
 $('flowLabel').textContent='科研分工'
 renderLabConsole()
 const mode=$('agentMode').value
 const agents=flow.nodes.filter(n=>n.type==='agent'&&(!['solo','quick'].includes(mode)||n.id===flow.start))
 setHTML($('labTeamStrip'),agents.map(n=>'<button data-do="flow" data-stage="'+esc(n.id)+'" title="调整分工 · '+esc(n.title)+'">'+badge(n.role)+'<span>'+esc(stageNames[n.id]||n.title)+'<small>'+esc(modelName(n.role))+'</small></span></button>').join(''))
 const run=t.researchRuns?.at(-1)
 const local=data.localOnly||(!t.researchConfig?.demo&&t.researchConfig?.local)
 $('labBadge').textContent=local?'本地处理':mode==='quick'?'直接回答':mode==='solo'?'独立执行':'目标模式'
 $('agentMode').disabled=!!(local||t.running)
 $('labTeamStrip').hidden=!!local
 $('labOptions').hidden=!!t.running
 $('labPolicy').textContent=local?'仅进行本地分析和归档，不调用模型。':({quick:'首位成员直接回答。只读群聊上下文，不检索、不运行工具。',solo:'首位成员独立完成研究和自查，不派发任务。',delegate:'主智能体规划，成员分工执行，独立复核并持续修订。',cluster:'按课题并行派发研究任务，汇总后撰写和复核。会额外消耗模型额度。'})[mode]
 if(shell.classList.contains('home')){
  $('date').textContent='SEOW   /   多智能体协作'
  $('greeting').textContent='科研群聊'
  $('room').textContent=t.title==='新群聊'?'新课题':t.title
 }
 if(t.running){
  if(run?.status==='进行中')$('status').textContent=mode==='quick'?'回答中':mode==='solo'?'独立执行中':labSteps[run.stage]+' · 第 '+(run.round||1)+' 轮'
 }else{
  editor.placeholder=run?'补充材料或提出下一步要求，按 Enter 继续研究…':'描述你的研究目标和希望得到的成果，按 Enter 开始…'
  $('send').title=run?'继续研究':'启动研究'
  $('send').setAttribute('aria-label',$('send').title)
  $('hint').textContent=local?'本地分析':'Enter 启动研究'
 }
}
async function navigateLab(back=false,fresh=false){
 const request=++navigation
 dismiss()
 try{
  const chats=data.tasks.filter(x=>!x.research)
  const last=data.tasks.find(x=>x.research&&x.id===sessionStorage.lastResearch)
  const target=back?(chats.find(x=>x.id===sessionStorage.lastChat)||chats[0])?.id||await api('new'):(!fresh&&last?last.id:await api('researchNew',{fresh:fresh&&!!(editor.value.trim()||pictures.get(id)?.length)}))
  if(request!==navigation)return
  pendingRoom=target;activity=false;await sync();editor.focus()
 }catch(e){error(e)}
}
function labCard(r){
 const busy=r.status==='进行中'&&t.running
 const done=r.status==='进行中'&&!busy?'已中断':r.status
 const tabs=Object.keys(labFiles).filter(k=>r.files.includes(k))
 const tag=r.agentMode==='quick'?'Quick':(r.demo?'模拟数据 · ':'')+(r.n?r.n+' 条有效记录':busy?'准备资料':'研究方案')
 return '<section class="labCard"><div class="row">'+icon('lab')+'<b>科研工作站</b><span class="grow"></span><span class="labTag">'+esc(busy?labSteps[r.stage]:done)+'</span></div>'+
 '<div class="labStats">'+esc(tag)+'<i></i>'+r.refs+' 条文献<i></i>'+(r.local?'本地处理':'模型协作')+
 (r.toolCalls?'<i></i>工具调用 '+r.toolCalls+' 次':'')+'</div>'+
 (busy?'<progress max="9" value="'+(r.stage+1)+'"></progress>':'')+
 (r.summary?'<p>'+esc(r.headline||r.summary.split('\n').slice(0,2).join(' '))+'</p>':'')+
 '<small>'+esc(r.notes.join(' '))+'</small>'+
 (r.pause?'<p class="labAlert">'+esc(r.pause)+'</p>':'')+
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
 const current=id, prev=reuse&&!t.researchConfig?.demo?t.researchConfig||{}:{}, priorPath=t.project||''
 let path=priorPath, revision=0, loading=false
 const preferred=new Set(prev.preferred||[])
 modal('科研设置 · 仅当前项目',
 '<div class="labIntro"><div><h2>科研工具与资料</h2><span>检索文献　→　设计实验　→　分析绘图　→　写作与复核</span></div><button id="labDemo">运行本地示例</button></div>'+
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
 '<label class="labWide" id="labToolchainWrap">科研工具链<select id="labToolchain"><option value="stage">分阶段工具链 · 按职责开放读写、检索、计算与技能</option><option value="full">全程工具链 · 所有科研工具全程可用</option><option value="readonly">只读核验 · 只读材料、文献检索与数据剖析</option><option value="off">仅技能说明 · 不开放工具调用</option></select></label>'+
 '<small id="labToolHelp" class="labWide labPrivacy"></small>'+
 '<small id="labDisclosure" class="labWide labPrivacy"></small>'+
 '<details class="labWide labEnvironment"><summary>工作环境 <small id="labRuntime">正在检查依赖…</small></summary><div id="labPackages"></div><small>每轮单独建立 work/，包含输入副本和文献快照。Python 和 PowerShell 使用本机权限，工作目录不提供系统隔离。只需阅读资料可选只读核验。</small></details>'+
 '<details id="labMethods" class="labWide"><summary>科研技能 <small id="labTotal">读取本机技能库…</small></summary>'+
 '<div class="labTools"><input type="search" id="labFilter" placeholder="搜用途、技能或项目" aria-label="搜索科研技能"><select id="labStage" aria-label="选择科研阶段"></select><select id="labRepo" aria-label="选择技能来源"></select></div>'+
 '<small>每阶段按课题自动匹配，勾选可指定优先项。这里登记方法与工具契约；模型只能调用科研工具链白名单中的本机工具，不会自动执行技能目录里的外部脚本。星标为收录时约数。</small>'+
 '<div id="labChosen"></div><div id="labHits"></div></details></div>'+
 '<div class="row labBottom"><small class="grow" id="labDestination"></small><button id="labSave">仅保存设置</button><button id="labStart" class="primary">开始研究 '+icon('arrow')+'</button></div>')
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
 $('labToolchain').value=labToolHelp[prev.toolchain]?prev.toolchain:'stage'
 if(data.localOnly){
  $('labMode').disabled=true
  $('labQuery').value=''
  $('labQuery').placeholder='纯本地模式不联网'
  $('labQuery').disabled=true
  $('labFromTopic').hidden=true
 }
 function status(){
  const same=reuse&&(path===priorPath||(!t.messages.length&&!t.events.length))
  const count=reuse?pictures.get(current)?.length:0
  const team=$('labMode').value==='team'
  $('labDestination').textContent=(same?'本项目新建一轮':'新建科研项目')+' · 原文件只读'+(count?' · 含 '+count+' 张图片':'')
  $('labDisclosure').textContent=team?'项目模型会收到研究问题、已选材料节选、统计摘要和本项目历史。协作会使用模型额度。':data.localOnly?'离线分析，不调用模型。':'不向模型发送资料。填写公开检索词后，仍会向文献平台发送该词。'
  $('labMethods').hidden=!team
  $('labToolchainWrap').hidden=$('labToolHelp').hidden=!team
  $('labToolchain').disabled=!team
  $('labToolHelp').textContent=team?(labToolHelp[$('labToolchain').value]||labToolHelp.stage):''
  $('labPath').textContent=path?path.split(/[\\/]/).pop():'未选择'
  $('labPath').title=path
  $('labClear').hidden=!path
  $('labPick').disabled=$('labClear').disabled=loading
  demo.disabled=method.disabled=x.disabled=y.disabled=loading
  $('labSave').disabled=go.disabled=loading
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
 $('labToolchain').onchange=status
 table.onchange=()=>columns()
 method.onchange=params
 async function start(isDemo,saveOnly=false){
  if(loading||go.disabled)return
  const local=isDemo||$('labMode').value==='local'
  const text=isDemo?'模拟数据上的一元回归与均值基线比较':topic.value.trim()
  if(!saveOnly&&!isDemo&&!path&&!text){topic.focus();return note('请填写课题或选择项目文件夹。')}
  const research=isDemo?{local:true,demo:true,toolchain:'off'}:{local,toolchain:local?'off':$('labToolchain').value,query:$('labQuery').value.trim(),brief:brief.value,table:table.value,method:method.value,x:x.value,y:y.value,papers:[...checks.querySelectorAll(':checked')].map(box=>box.value)}
  $('labSave').disabled=go.disabled=demo.disabled=true
  try{
   research.agentMode=$('agentMode').value
   if(!local)research.preferred=[...preferred]
   const images=reuse&&!isDemo&&!saveOnly?pictures.get(current)||[]:[]
   if(images.length&&path!==priorPath&&t.messages.length)throw Error('换项目时请先移除原群的图片。')
   if(images.length&&local)throw Error('本地处理不发送图片，请移除图片或选择模型协作。')
   const target=await api(saveOnly?'researchSave':'researchStart',{id:current,path:isDemo?'':path,reuse:reuse&&!isDemo,text,research,images,vision:visionChoice.get(current)||'ocr'})
   if(!live())return
   if(saveOnly){
    drafts.set(target,text)
    if(target===id){editor.value=text;resize()}
   }else if(reuse&&!isDemo&&target===current){pictures.delete(current);drafts.delete(current);if(id===current){editor.value='';resize()}}
   dialog.close();activity=false;navigation++;pendingRoom=target;lastFeed='';await sync()
   if(saveOnly)note('已保存科研设置，发送消息后开始协作。')
   scrollBox.scrollTop=scrollBox.scrollHeight
  }catch(e){error(e);if(live())$('labSave').disabled=go.disabled=demo.disabled=false}
 }
 $('labSave').onclick=()=>start(false,true)
 api('researchEnvironment').then(env=>{
  if(!live())return
  $('labRuntime').textContent='Python '+env.python+' · '+(env.missing.length?'缺少 '+env.missing.join('、'):'核心依赖齐全')
  $('labPackages').innerHTML=Object.entries(env.packages).map(([pkg,v])=>'<span class="chip">'+esc(pkg)+' '+esc(v||'未安装')+'</span>').join('')
 }).catch(e=>{if(live())$('labRuntime').textContent=e.message})
 go.onclick=()=>start(false)
 demo.onclick=()=>start(true)
 files(reuse)
 labSkillPicker(current,reuse,preferred).catch(e=>{if(live())$('labTotal').textContent=e.message})
 topic.focus()
}
$('research').onclick=()=>navigateLab()
$('labNew').onclick=()=>navigateLab(false,true)
$('labBack').onclick=()=>navigateLab(true)
$('labOptions').onclick=()=>openLab(true,editor.value)

function labDetails(members){
 const cfg=t.researchConfig||{}
 return '<h4>科研分工<button data-do="flow">调整</button></h4>'+roster(members)+
 '<h4>科研工具与资料<button data-do="labOptions" '+(t.running?'disabled':'')+'>设置</button></h4><p class="path">'+esc(t.project||'未绑定目录')+'</p>'+
 '<p>'+esc(cfg.table||'无数据表')+' · '+(cfg.papers?.length||0)+' 份 PDF</p>'+
 '<h4>共享技能<button data-do="skills">管理</button></h4><p>'+esc(t.allSkills?'全库可用':'已选 '+t.skills.length+' 项')+'</p>'
}
function openLabTeam(stage){
 const current=id, nodes=t.groupFlow.nodes.filter(n=>n.type==='agent')
 modal('科研分工 · 仅当前项目','<small>可分别指定模型、思考强度和职责。撰写与复核须使用不同模型。Quick 和 Solo 仅使用首位成员。</small>'+
 '<div id="labAgents">'+nodes.map((n,i)=>'<section class="labAgent"><div class="row"><strong>'+esc(n.title)+'</strong>'+
 '<select aria-label="负责模型">'+roleOptions(n.role)+'</select><select aria-label="思考强度">'+wfEffortOptions(n.role,n.effort)+'</select></div>'+
 '<details '+(stage===n.id?'open':'')+'><summary>职责与交付要求</summary><textarea aria-label="职责" rows="5" maxlength="12000">'+esc(n.prompt)+'</textarea></details></section>').join('')+
 '</div><label>DeepSeek 版本<select id="labDS">'+Object.entries(data.dsModels).map(([k,v])=>'<option value="'+esc(k)+'">'+esc(v)+'</option>').join('')+'</select></label>'+
 '<div class="row labBottom"><small class="grow">'+(t.running?'本轮结束后可修改':'不影响普通群聊和其他科研项目')+'</small><button class="primary" id="saveLabTeam">保存分工</button></div>')
 dialog.classList.add('labDialog')
 $('labDS').value=t.dsModel
 const rows=[...$('labAgents').children],save=$('saveLabTeam')
 rows.forEach(row=>{
  const [role,effort]=row.querySelectorAll('select')
  role.onchange=()=>effort.innerHTML=wfEffortOptions(role.value,'auto')
 })
 if(stage)rows[nodes.findIndex(n=>n.id===stage)]?.scrollIntoView({block:'center'})
 if(t.running){for(const el of $('modal').querySelectorAll('input,select,textarea,button'))el.disabled=true;return}
 save.onclick=async()=>{
  const members={}
  rows.forEach((row,i)=>{
   const [role,effort]=row.querySelectorAll('select')
   members[nodes[i].id]={role:role.value,effort:effort.value,prompt:row.querySelector('textarea').value}
  })
  save.disabled=true
  try{
   await api('researchTeam',{id:current,members,dsModel:$('labDS').value})
   if(save===$('saveLabTeam'))dialog.close()
   await sync();note('已保存本项目的科研分工')
  }catch(e){error(e);save.disabled=false}
 }
}


const labModes=new Map(),seenQuestions=new Set()
$('agentMode').onchange=()=>{
 labModes.set(id,$('agentMode').value)
 renderLab(t.groupFlow)
}
$('labConsole').onclick=()=>{
 modal('科研任务控制台','<div id="labQuestion"></div><div id="labJobs"></div>'+
 '<div id="labCommand"><div class="row"><select id="labTarget" aria-label="执行对象"></select><input id="labInstruction" maxlength="400" placeholder="派发任务、发消息或添加待办"><button id="labDispatch">发送</button></div></div>'+
 '<h3>定时任务</h3><div id="labTimers"></div><div class="row"><input id="labCron" aria-label="Cron 时间" value="0 9 * * 1-5"><button id="addCron">创建</button></div>'+
 '<textarea rows="2" maxlength="4000" id="cronGoal" placeholder="定时发送到本项目的研究目标"></textarea>'+
 '<small>本机时间，依次为分、时、日、月、星期（周日为 0）。示例为工作日 9 点。启用后按项目配置执行并消耗额度，服务关闭不运行，项目忙时跳过。</small>')
 dialog.classList.add('labDialog')
 $('labDispatch').onclick=()=>{
  const value=$('labInstruction').value.trim(),target=$('labTarget').value
  if(!value)return note('请填写任务或消息。')
  const [kind,who]=target.split('/')
  if(kind==='todo')labAction('TodoWrite',{todos:[...(t.researchConsole.todos||[]),{content:value,status:'pending'}]})
  else if(kind==='task')labAction('TaskCreate',{stage:who,prompt:value})
  else labAction('SendMessage',{to:who,message:value})
  $('labInstruction').value=''
 }
 $('addCron').onclick=()=>labAction('CronCreate',{cron:$('labCron').value,prompt:$('cronGoal').value})
 renderLabConsole()
}
async function labAction(name,args){
 try{
  await api('researchControl',{run:t.researchConsole?.run,name,args})
  $('warning').textContent=''
  await sync()
 }catch(e){error(e)}
}
function renderLabConsole(){
 const c=t.researchConsole||{},jobs=c.tasks||[],q=c.question,timers=t.researchCrons||[]
 const live=t.running&&c.run&&!c.closed,waiting=live&&q?.status==='waiting'
 const mode=labModes.get(id)||t.researchConfig?.agentMode||'delegate'
 $('agentMode').value=t.running&&c.mode?c.mode:mode
 $('labConsole').classList.toggle('waiting',!!waiting)
 $('labLive').textContent=waiting?'等待回答':c.plan&&live?'只读规划中':jobs.length?jobs.filter(j=>j.status==='completed').length+' / '+jobs.length+' 项交付':timers.length?timers.filter(x=>x.enabled).length+' 个定时任务已启用':''
 if(waiting&&!dialog.open&&!seenQuestions.has(q.id)){seenQuestions.add(q.id);$('labConsole').click();return}
 if(!dialog.open||!$('labJobs'))return
 const command=live&&c.mode!=='quick'&&t.researchConfig?.toolchain!=='off'
 $('labCommand').hidden=!command
 const target=$('labTarget'),choice=target.value
 setHTML(target,'<option value="todo">添加待办</option>'+(['delegate','cluster'].includes(mode)?
 ['literature','design','analysis','paper'].map(k=>'<option value="task/'+k+'">派发 · '+stageNames[k]+'</option>').join('')+
 jobs.map(j=>'<option value="msg/'+esc(j.id)+'">消息 · '+esc(j.id)+'</option>').join(''):''))
 if([...target.options].some(o=>o.value===choice))target.value=choice
 setHTML($('labQuestion'),waiting?'<h3>需要你补充</h3><small>截至 '+new Date(q.deadline*1000).toLocaleTimeString()+'</small>'+
 q.questions.map((x,i)=>'<label>'+esc(x.question)+'<input list="labQ'+i+'" maxlength="2000" placeholder="选择建议或直接输入"><datalist id="labQ'+i+'">'+x.options.map(o=>'<option value="'+esc(o)+'"></option>').join('')+'</datalist></label>').join('')+
 '<div class="row"><button id="labAnswer" class="primary">提交回答</button><button id="labSkip">跳过</button></div>':
 q?'<p>提问状态 · '+esc(({answered:'已回答',skipped:'已跳过',timeout:'已超时',interrupted:'已打断'})[q.status]||'已结束')+'</p>':'')
 if(waiting){
  $('labAnswer').onclick=()=>labAction('Answer',{id:q.id,answers:[...$('labQuestion').querySelectorAll('input')].map(el=>el.value)})
  $('labSkip').onclick=()=>labAction('Answer',{id:q.id,skip:true})
 }
 const state={pending:'待启动',queued:'等待',running:'执行中',completed:'完成',stopping:'停止中',stopped:'已停止',failed:'失败'}
 setHTML($('labJobs'),'<h3>后台任务'+(live&&c.tree?' · 独立副本 '+esc(c.tree):'')+'</h3>'+
 (jobs.map(j=>'<section class="labJob"><div class="row"><b>'+esc(j.id)+' · '+esc(modelName(j.role))+'</b><small>'+esc(state[j.status])+'</small>'+
 (live&&j.status==='pending'?'<button data-begin="'+esc(j.id)+'">启动</button>':'')+
 (live&&['pending','queued','running'].includes(j.status)?'<button data-halt="'+esc(j.id)+'">停止</button>':'')+'</div>'+esc(j.prompt)+
 (j.output?'<details><summary>查看输出</summary><pre>'+esc(j.output)+'</pre></details>':'')+'</section>').join('')||'<small>暂无后台任务</small>')+
 (c.messages||[]).map(m=>'<p>'+esc(m.sender)+' → '+esc(m.to)+'　'+esc(m.message)+'</p>').join('')+
 '<h3>待办</h3>'+(c.todos||[]).map((v,i)=>'<label class="row"><input type="checkbox" data-todo="'+i+'" '+(v.status==='completed'?'checked ':'')+(command?'':'disabled')+'>'+esc(v.content)+'</label>').join(''))
 $('labJobs').onclick=e=>{
  const {halt,todo,begin}=e.target.dataset
  if(begin)labAction('TaskUpdate',{id:begin,status:'in_progress'})
  if(halt)labAction('TaskStop',{id:halt})
  if(todo!==undefined)labAction('TodoWrite',{todos:c.todos.map((v,i)=>i===Number(todo)?{...v,status:e.target.checked?'completed':'pending'}:v)})
 }
 setHTML($('labTimers'),timers.map(x=>'<section class="labJob">'+esc(x.prompt)+'<div class="row"><code>'+esc(x.cron)+'</code><small class="grow">'+esc(x.status)+'</small><button data-timer="'+esc(x.id)+'">'+(x.enabled?'暂停':'启用')+'</button><button data-remove="'+esc(x.id)+'">删除</button></div></section>').join(''))
 $('labTimers').onclick=e=>{
  const {timer,remove}=e.target.dataset
  if(timer)labAction('CronToggle',{id:timer})
  if(remove)labAction('CronDelete',{id:remove})
 }
}
