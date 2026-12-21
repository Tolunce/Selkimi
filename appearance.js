'use strict'
// Local appearance settings. Defaults stay modern; the classic theme restores
// the Longma/Feiyu mascots. Optional avatars are generated locally by DiceBear
// (vendored in avatar-engine.js) or use a small image stored by appearance.py.
let appearanceState={theme:'modern',avatars:{}}
let appearanceDraft=null,appearanceEdit=null,appearanceUploadRole=null
const AP_ROLES=['GPT','DS','gemini','claude','qwen','openai']
const AP_ROLE_LABEL={GPT:'GPT · 龙妈',DS:'DeepSeek · 肥鱼',gemini:'Gemini',claude:'Claude',qwen:'Qwen',openai:'OpenAI 兼容'}
const AP_STYLE_LABEL={initials:'字母徽章',lorelei:'手绘人物',adventurer:'冒险者',funEmoji:'趣表情',thumbs:'拇指',shapes:'几何'}
const AP_PALETTE={GPT:'e2ece5',DS:'dce8f3',gemini:'e9e2f7',claude:'f2e4d7',qwen:'e2ebf7',openai:'e8eae6'}
const avatarEngineCache=new Map()

function applyAppearance(a){
 appearanceState=(a&&typeof a==='object')?{theme:a.theme==='classic'?'classic':'modern',avatars:(a.avatars&&typeof a.avatars==='object')?a.avatars:{}}:{theme:'modern',avatars:{}}
 document.documentElement.dataset.theme=appearanceState.theme
}
function avatarKey(role){const s=String(role||'');return s==='GPT'||s==='DS'?s:s.split(':')[0]}
function letterAvatar(role){
 const x=String(role||'?'),letter=x==='DS'?'D':x==='GPT'?'G':x.slice(0,1).toUpperCase()
 return '<i class="avatar '+(x==='DS'?'blue':x==='GPT'?'pine':'')+'" aria-hidden="true">'+esc(letter)+'</i>'
}
function dicebearAvatar(config){
 const key=JSON.stringify([config.style,config.seed,config.background])
 if(avatarEngineCache.has(key))return avatarEngineCache.get(key)
 let src=''
 try{src=window.SelkimiAvatarEngine?.render(config.style,{seed:config.seed,background:config.background})||''}catch(e){console.warn('Selkimi avatar',e)}
 avatarEngineCache.set(key,src)
 return src
}
function classicMascotState(role,m,last){
 let pose='idle',motion=false
 if(m){
  const text=String(m.text||'').trim(),active=!!(last&&t&&t.running&&m.partial)
  if(active)pose=text?'typing':'thinking'
  else if(m.partial)pose='sleep'
  else if(/^(需修改|异常|失败)|未通过校验/.test(text))pose='frustrated'
  else if(/^(你好|您好|嗨|Hello|Hi\b|早上好|晚上好)/i.test(text))pose='wave'
  else if(/^(晚安|休息|已暂停|已停止)/.test(text))pose='sleep'
  else if(/^(发现|警告|注意|意外)/.test(text))pose='surprised'
  else if(/^(已验证|验证通过|自测通过)/.test(text))pose='smug'
  else if(/^(已写入|审查通过|已完成|成功)/.test(text))pose='success'
  else if(/^(推荐方案|分工方案|定位文件|分析思路)/.test(text))pose='thinking'
  motion=active||!!(last&&pose!=='idle'&&Date.now()/1000-(Number(m.at)||0)<5)
 }
 return {pose,motion}
}
function avatarMarkup(role,state,m,last){
 const avatars=(state&&state.avatars)||{},key=avatarKey(role),chosen=avatars[key]
 if(chosen?.kind==='dicebear'){
  const src=dicebearAvatar(chosen)
  if(src)return '<i class="avatar avatar-custom" aria-hidden="true"><img src="'+esc(src)+'" alt=""></i>'
 }
 if(chosen?.kind==='image'){
  const src=chosen.dataUrl||(chosen.file?'/avatars/'+encodeURIComponent(chosen.file):'')
  if(src)return '<i class="avatar avatar-custom" aria-hidden="true"><img src="'+esc(src)+'" alt=""></i>'
 }
 if(state&&state.theme==='classic'&&(role==='GPT'||role==='DS')){
  const pose=classicMascotState(role,m,last)
  return '<i class="avatar mascot '+role.toLowerCase()+'-'+pose.pose+(pose.motion?' motion':'')+'" aria-hidden="true"></i>'
 }
 return ''
}
function avatarPreview(role,state){return avatarMarkup(role,state)||letterAvatar(role)}

function apEscape(s){return esc(s)}
function appearanceHTML(){
 const d=appearanceDraft||{theme:'modern',avatars:{}}
 let h='<div class="apPanel"><p class="apIntro">把界面风格和每位成员的形象调成你喜欢的样子。设置只保存在这台电脑；默认是全新 Selkimi 外观。</p>'
 h+='<section class="apSection"><h4>界面主题</h4><div class="apThemes">'
 for(const [id,title,desc] of [['modern','全新 Selkimi · 默认','暖白纸张、松绿强调色、字母头像'],['classic','龙妈与肥鱼 · 暖白松绿','手绘海岸、衬线字体 · 原版动态形象']]){
  h+='<button type="button" class="apTheme '+id+(d.theme===id?' selected':'')+'" data-av="theme" data-v="'+id+'" aria-pressed="'+(d.theme===id)+'"><span class="apSwatch '+id+'"><i></i><i></i><i></i></span><b>'+title+'</b><small>'+desc+'</small></button>'
 }
 h+='</div></section><section class="apSection"><h4>成员形象</h4><p class="apHint">“跟随主题”使用当前主题默认形象；也可以选择开源 DiceBear 生成，或上传自己的图片。</p><div class="apRoles">'
 for(const role of AP_ROLES)h+=apRoleHTML(role,d)
 h+='</div></section><div class="apFoot"><small>头像生成：DiceBear（MIT）。Lorelei、Shapes、Thumbs 为 CC0；Adventurer、Fun Emoji 为 CC BY 4.0。所有生成与图片裁剪都在这台电脑上完成。</small><span class="grow"></span><button type="button" data-av="cancel">取消</button><button type="button" class="primary" id="avSave" data-av="save">保存并应用</button></div></div>'
 return h
}
function apRoleHTML(role,d){
 const chosen=d.avatars?.[role],editing=appearanceEdit===role
 let status='跟随主题 · 默认'
 if(chosen?.kind==='dicebear')status='DiceBear · '+ (AP_STYLE_LABEL[chosen.style]||chosen.style)
 if(chosen?.kind==='image')status='自定义图片'
 let h='<div class="apRoleBlock'+(editing?' editing':'')+'"><div class="apRole"><span class="apPreview">'+avatarPreview(role,d)+'</span><span class="apWho"><b>'+apEscape(AP_ROLE_LABEL[role]||role)+'</b><small>'+apEscape(status)+'</small></span><button type="button" data-av="edit" data-role="'+role+'" aria-expanded="'+editing+'">'+(editing?'收起':'自定义')+'</button></div>'
 if(editing)h+=apEditorHTML(role,d,chosen||{})
 return h+'</div>'
}
function apEditorHTML(role,d,chosen){
 const style=chosen.kind==='dicebear'?chosen.style:'lorelei'
 const seed=chosen.kind==='dicebear'?chosen.seed:(AP_ROLE_LABEL[role]||role).split(' · ')[0]
 const bg=chosen.kind==='dicebear'&&chosen.background?chosen.background:AP_PALETTE[role]
 let h='<div class="apEditor"><div class="row apEditorHead"><b>自定义 '+apEscape(AP_ROLE_LABEL[role]||role)+' 的形象</b><span class="grow"></span>'
 if(chosen.kind)h+='<button type="button" data-av="auto" data-role="'+role+'">跟随主题</button>'
 h+='<button type="button" data-av="upload" data-role="'+role+'">上传图片</button><input type="file" id="avFile" accept="image/png,image/jpeg,image/webp" hidden></div>'
 h+='<div class="apStyles">'
 for(const [id,label] of Object.entries(AP_STYLE_LABEL)){
  const src=dicebearAvatar({style:id,seed:seed,background:bg})
  h+='<button type="button" class="apStyle'+(style===id&&chosen.kind==='dicebear'?' selected':'')+'" data-av="style" data-role="'+role+'" data-v="'+id+'" title="'+label+'"><img src="'+apEscape(src)+'" alt=""><small>'+label+'</small></button>'
 }
 h+='</div><div class="apControls"><label>关键词<input id="avSeed" type="text" maxlength="80" value="'+apEscape(seed)+'" placeholder="输入任意词，生成不同形象"></label><label>底色<input id="avBg" type="color" value="#'+apEscape(bg)+'"></label><button type="button" data-av="generate" data-role="'+role+'">用 DiceBear 生成</button></div>'
 h+='<p class="apHint">点上面的风格可立即预览；改关键词或底色后再点“用 DiceBear 生成”。上传图片会裁剪成方形并缩到 144×144。</p></div>'
 return h
}
function paintAppearance(){
 const main=$('modal');if(!main||!appearanceDraft)return
 const top=main.scrollTop
 const previous=main.querySelector('.apRoleBlock.editing [data-role]')?.dataset.role
 main.innerHTML=appearanceHTML();main.scrollTop=top
 if(appearanceEdit&&appearanceEdit!==previous)enter(main.querySelector('.apEditor'),0,-6,170)
}
async function openAppearance(){
 appearanceDraft=JSON.parse(JSON.stringify(appearanceState||{theme:'modern',avatars:{}}))
 if(!appearanceDraft.avatars||typeof appearanceDraft.avatars!=='object')appearanceDraft.avatars={}
 appearanceEdit=null;appearanceUploadRole=null
 modal('形象与界面',appearanceHTML());dialog.classList.add('appearanceDialog')
}
function apReadColor(){const value=($('avBg')?.value||'').replace('#','').toLowerCase();return /^[0-9a-f]{6}$/.test(value)?value:''}
function apReadSeed(role){return ($('avSeed')?.value||'').trim().slice(0,80)||(AP_ROLE_LABEL[role]||role).split(' · ')[0]}
function resizeAvatarFile(file){return new Promise((resolve,reject)=>{
 if(!file||!/^image\/(png|jpeg|webp)$/i.test(file.type))return reject(new Error('请上传 PNG、JPEG 或 WebP 图片'))
 if(file.size>20*1024*1024)return reject(new Error('图片太大，请选择 20MB 以内的图片'))
 const url=URL.createObjectURL(file),img=new Image()
 img.onload=()=>{URL.revokeObjectURL(url);try{
  const canvas=document.createElement('canvas');canvas.width=canvas.height=144
  const side=Math.min(img.naturalWidth||img.width,img.naturalHeight||img.height)
  if(!side)return reject(new Error('无法读取这张图片'))
  const sx=((img.naturalWidth||img.width)-side)/2,sy=((img.naturalHeight||img.height)-side)/2
  canvas.getContext('2d').drawImage(img,sx,sy,side,side,0,0,144,144)
  let out=canvas.toDataURL('image/webp',0.86)
  if(out.length>245000)out=canvas.toDataURL('image/jpeg',0.78)
  if(out.length>245000)return reject(new Error('图片压缩后仍然过大，请换一张更简单的图片'))
  resolve(out)
 }catch(err){reject(new Error('图片处理失败，请换一张图片'))}}
 img.onerror=()=>{URL.revokeObjectURL(url);reject(new Error('图片解析失败'))}
 img.src=url
})}
async function saveAppearance(){
 const btn=$('avSave');if(!btn||btn.disabled||!appearanceDraft)return
 btn.disabled=true
 const payload=JSON.parse(JSON.stringify(appearanceDraft))
 try{
  const saved=await api('appearanceSave',{appearance:payload})
  applyAppearance(saved);if(data)data.appearance=saved
  dialog.close();await sync();note('外观已更新')
 }catch(e){if($('avSave'))$('avSave').disabled=false;error(e)}
}
$('modal').addEventListener('click',e=>{
 const b=e.target.closest('[data-av]');if(!b||!appearanceDraft||!dialog.classList.contains('appearanceDialog'))return
 const action=b.dataset.av,role=b.dataset.role,key=role?avatarKey(role):''
 if(action==='theme'){appearanceDraft.theme=b.dataset.v==='classic'?'classic':'modern';paintAppearance();return}
 if(action==='edit'){appearanceEdit=appearanceEdit===key?null:key;paintAppearance();return}
 if(action==='cancel'){dialog.close();return}
 if(action==='save'){saveAppearance();return}
 if(!key||!AP_ROLES.includes(key))return
 appearanceUploadRole=null
 if(action==='auto'){delete appearanceDraft.avatars[key];paintAppearance();return}
 if(action==='style'){
  const had=appearanceDraft.avatars[key]||{}
  appearanceDraft.avatars[key]={kind:'dicebear',style:b.dataset.v,seed:had.seed||apReadSeed(key),background:had.background||apReadColor()||AP_PALETTE[key]}
  paintAppearance();return
 }
 if(action==='generate'){
  const had=appearanceDraft.avatars[key]||{},style=had.kind==='dicebear'?had.style:'lorelei'
  appearanceDraft.avatars[key]={kind:'dicebear',style:style,seed:apReadSeed(key),background:apReadColor()||AP_PALETTE[key]}
  paintAppearance();return
 }
 if(action==='upload'){
  appearanceUploadRole=key;const input=$('avFile');if(input)input.click();return
 }
})
$('modal').addEventListener('change',async e=>{
 if(e.target.id!=='avFile'||!appearanceUploadRole||!appearanceDraft)return
 const key=appearanceUploadRole,file=e.target.files&&e.target.files[0];appearanceUploadRole=null
 if(!file)return
 try{
  const dataUrl=await resizeAvatarFile(file)
  appearanceDraft.avatars[key]={kind:'image',dataUrl:dataUrl}
  appearanceEdit=key;paintAppearance()
 }catch(err){if($('warning'))$('warning').textContent=err.message||String(err)}
})
$('appearance').onclick=()=>openAppearance().catch(error)
