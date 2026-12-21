'use strict'
// Inline strokes keep icons aligned and inherit the foreground of their controls.
const marks={
 lab:'M8 3h8M10 3v6L4 19q-1 2 1.5 2h13q2.5 0 1.5-2L14 9V3M7 14q3-1.6 5 0t5 0M10 17h.01M14.5 18h.01',
 routeEye:'M2 12Q12 -3 22 12Q12 27 2 12ZM9 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0',
 more:'M5 12h.1M12 12h.1M19 12h.1',
 picture:'M3 4h18v16H3ZM3 16l5-5 4 4 3-3 6 6M16 8h.1',
 pin:'M9 3h6l-1 7 4 4v1H6v-1l4-4ZM12 15v6',
 trash:'M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
 panel:'M4 3.5h16q1.5 0 1.5 1.5v14q0 1.5-1.5 1.5H4q-1.5 0-1.5-1.5V5q0-1.5 1.5-1.5ZM9 4v16',
 plus:'M12 4v16M4 12h16', search:'M17.3 10.4a7 7 0 1 1-14 0 7 7 0 1 1 14 0ZM15.5 15.5l5.5 5.5',
 flow:'M3 3h6v6H3ZM15 15h6v6h-6ZM9 6h6q3 0 3 3v6M6 9v6q0 3 3 3h6',
 books:'M3 4h4v16H3zM10 4v16M14 5l4-1 4 15-4 1z',
 boxes:'M12 2 3 7v10l9 5 9-5V7ZM3 7l9 5 9-5M12 12v10M7.5 4.5l9 5v5',
 keyboard:'M2 5h20v14H2ZM6 9h.3m3.5 0h.3m3.5 0h.3m3.5 0h.3M6 12h.3m3.5 0h.3m3.5 0h.3m3.5 0h.3M8 15.5h8',
 chat:'M21 11.6c0 5-4 8.5-9.1 8.5-1.4 0-2.7-.2-4-.8L3 21l1.4-4.9A8.4 8.4 0 0 1 3 11.6C3 6.7 7 3 12 3s9 3.7 9 8.6Z',
 list:'M3 6h1m4 0h13M3 12h1m4 0h13M3 18h1m4 0h13',
 people:'M13 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM2 20v-1a6 5 0 0 1 6-5h2a6 5 0 0 1 6 5v1M16 4a4 4 0 0 1 0 8m2 2q4 1 4 6',
 folder:'M2 6q0-2 2-2h5l3 3h8q2 0 2 2v9q0 2-2 2H4q-2 0-2-2ZM2 10h20',
 up:'M12 20V4M5 11l7-7 7 7',down:'M6 9l6 6 6-6',next:'M9 6l6 6-6 6',
 close:'M5 5l14 14M5 19 19 5',stop:'M6 6h12v12H6z',copy:'M8 8h12v13H8zM4 16V3h12',
 pen:'M4 16 17 3l4 4L8 20l-5 1zm10-10 4 4',tick:'M4 12l5 5L20 6',
 arrow:'M3 12h18m-6-6 6 6-6 6',log:'M4 4h16v16H4zM8 9l3 3-3 3m5 0h3',
 gauge:'M4 14a8 8 0 1 1 16 0M12 14l3.8-4.8M3.5 19h17',
 palette:'M12 3a9 9 0 1 0 0 18h1.5a2 2 0 0 0 0-4H12a2 2 0 0 1 0-4h4a5 5 0 0 0 5-5c0-3-4-5-9-5ZM7.5 10h.1M9.5 6.5h.1M14.5 6.5h.1M17.5 10h.1'
}
function icon(key){
 return '<svg class="ico" width="20" height="20" viewBox="0 0 24 24" aria-hidden="true"><path d="'+marks[key]+'"/></svg>'
}
for(const el of document.querySelectorAll('[data-icon]')){
 el.insertAdjacentHTML('afterbegin',icon(el.dataset.icon))
 if(el.title&&!el.textContent.trim())el.setAttribute('aria-label',el.title)
}

// A small coastal print. Deterministic hatch lines so the shoreline never shifts.
function coast(){
 let seed=317
 const rnd=()=>((seed=seed*16807%2147483647)/2147483647)
 const ink='#214b48',paper='#fcfbf7'
 let s='<svg preserveAspectRatio="xMidYMax meet" viewBox="0 0 760 202" xmlns="http://www.w3.org/2000/svg" fill="none" stroke-linejoin="round" stroke-linecap="round">'
 function path(d,color=ink,width=1,fill='none'){
  s+='<path d="'+d+'" stroke="'+color+'" stroke-width="'+width+'" fill="'+fill+'"/>'
 }
 function line(x,y,dx,dy,c,w){path('M'+x+' '+y+'l'+dx+' '+dy,c,w)}
 function bird(x,y,k,delay){
  // Pivot each wing at the breast. Each gull coasts between short beats.
  s+='<g transform="translate('+(x+9*k)+' '+(y+3*k)+') scale('+k+')" style="--beat:'+delay+'s">'
  path('M0 0Q-4-5-9-3',ink,1.45)
  path('M0 0Q2-5 8-6',ink,1.45)
  s+='</g>'
 }
 s+='<defs><linearGradient id="beam"><stop stop-color="#ffb04d" stop-opacity=".63"/><stop offset="1" stop-color="#ffce81" stop-opacity="0"/></linearGradient>'+
  '<radialGradient id="halo"><stop stop-color="#ffefac"/><stop offset="1" stop-color="#ffbc64" stop-opacity="0"/></radialGradient></defs>'
 s+='<circle cx="503" cy="84" r="40" fill="#e77c55"/>'
 s+='<g class="haze">'
 for(let j=0;j<16;j++)line(447+rnd()*46,85+j*2.5,36+rnd()*55,0,paper,.5+rnd()*1.4)
 s+='</g><g class="flock">'
 bird(386,65,1.3,-1.5);bird(410,75,.76,-.95);bird(420,53,.84,-3.7)
 s+='</g><g class="flock distant">'
 bird(682,48,.78,-2.4);bird(699,40,.58,-2.8)
 s+='</g><g class="clouds">'
 for(const [x,y,w] of [[282,100,56],[310,95,36],[548,62,60],[566,57,30],[477,75,58],[458,78,32],[355,85,30]])line(x,y,w,-.2,'#90a8a0',.8)
 s+='</g>'
 // The opposite shore
 for(let j=0;j<2;j++){
  let d='M228 145',col=j?'#9db9ae':'#cedad0'
  for(let x=230;x<750;x+=3){
   let h=Math.max(0,1-Math.abs(x-(j?425:381))/(j?91:138))* (j?22:36)+Math.max(0,1-Math.abs(x-635)/120)*54
   d+='L'+x+' '+(144-h*(.8+.1*Math.cos(x/9)+rnd()*.13)-rnd()*2)
  }
  path(d+'V146H228z',col,.5,col)
 }
 // Move a few layers of hatch marks, not hundreds of individual paths.
 for(let layer=0;layer<3;layer++){
  s+='<g class="ripples" style="--tide:'+(-layer*2.1)+'s">'
  for(let i=0;i<70;i++){
   const y=145+rnd()*54,x=180+(y-145)*2+rnd()*420
   line(x,y,3+rnd()*32,0,(Math.abs(x-493)<rnd()*40)?'#ea976c':rnd()>.7?'#4e817b':'#b0c7bf',rnd()+.35)
  }
  s+='</g>'
 }
 for(let j=0;j<3;j++){
  s+='<g class="glints" style="--spark:'+(-j*1.2)+'s">'
  for(let i=0;i<5;i++)line(487+Math.sin(i*5+j)*11,148+i*11+j*3,8+i*2,0,'#f3ab6e',1.35)
  s+='</g>'
 }
 function boat(x,y,k,cls){
  s+='<g transform="translate('+x+' '+y+') scale('+k+')"><g class="boat '+cls+'"><g class="hull">'
  path('M-17 0L18-1 11 5H-10Z',ink,1,ink)
  path('M2-44L-13-4H2Z M5-34L14-4H5Z',ink,1,paper)
  line(2,-48,0,49,ink,1.6)
  s+='</g>'
  line(-8,8,24,0,ink,1)
  s+='</g></g>'
 }
 boat(452,155,.83,'near');boat(529,142,.4,'far')
 // Headland, rocks and windswept pines
 path('M525 154l14-8 14-4 11-8 15-1 10-9 30-6 37 1 20-8 40 5 13 11 31 4v72h-26l-15-8-12 1-34-14-5-13-32-4-18-9Z',ink,1,ink)
 for(let i=0;i<225;i++){
  let x=552+rnd()*207,y=128+Math.max(0,600-x)*.36+rnd()*15+Math.max(0,x-628)*rnd()*.27
  line(x,y,-rnd()*11,rnd()*5,'#86a69a',.45+rnd()*.65)
 }
 function pine(x,y,h){
  line(x,y-h,0,h,ink,h*.033)
  for(let j=1;j<17;j++){
   let yy=y-h+h*j/20,w=h*(.018+j*.011)
   path('M'+x+' '+(yy-h*.13)+'l'+[-w*(.6+rnd()),h*.21]+'l'+[w,-h*.04]+'l'+[w,h*.03]+'Z',ink,.8,ink)
  }
 }
 for(let x=639;x<760;x+=6)pine(x,140-rnd()*6,(x-615)*.42+rnd()*35)
 for(let x=584;x<612;x+=6)pine(x,134,12+rnd()*18)
 // Lighthouse
 s+='<g transform="translate(619 49)"><g class="beacon" opacity="0">'
 path('M0-4L194-26V23L0 4Z','none',0,'url(#beam)')
 s+='</g></g>'
 path('M602 126l9-68h17l9 68z',ink,1.7,paper)
 path('M622 58h6l9 68-9-1z',ink,.6,'#668f85')
 path('M608 80h23l2 14h-27z','#bf5739',1,'#d76a47')
 path('M606 55h27l-4 6h-19zM609 42l10-8 11 8z',ink,1.5,ink)
 path('M612 43h15v12h-15z',ink,2,'#f4b56e')
 path('M619 33v-7m-4 17v12m8-12v12m-17 0v-6h27v6M619 68v5m0 28v5m0 10v9',ink,2)
 s+='<g class="lamp" opacity="0"><circle cx="619" cy="49" r="21" fill="url(#halo)"/><circle cx="619" cy="49" r="3.5" fill="#fff9d4"/></g>'
 path('M637 126v-17h23v17z',ink,1,paper)
 path('M633 110l7-9h17l7 9z',ink,1,ink)
 for(let x=641;x<660;x+=6)line(x,116,0,6,ink,2)
 // Pier and harbour cat
 path('M239 174h163v6H217m44 0v22m49-22v22m73-22v22',ink,3,ink)
 for(let x of [253,305,388])line(x,165,0,37,ink,5)
 path('M332 173q-2-12 7-22l13 1q10 9 8 21z',ink,1.5,ink)
 s+='<g class="catHead">'
 path('M339 151q-8-6-6-15l1-10 8 7 8-1 7-7 1 13q3 8-6 14l-6 1Z',ink,1.5,ink)
 s+='</g><g class="catTail">'
 path('M351 171Q329 176 324 169C318 161 314 168 314 173C312 183 321 187 315 193',ink,4.6)
 s+='</g>'
 path('M339 151q7 4 14 0','#f3a270',2)
 path('M190 202l21-17 16 2 15-9 17 5 17-2 24 21Z',ink,1,ink)
 for(let x=210;x<279;x+=5)pine(x,198,13+rnd()*29)
 return s+'</svg>'
}
try {
 const illustration=document.getElementById('coast')
 if(illustration)illustration.innerHTML=coast()
}catch(e){console.warn('Selkimi illustration',e)}
