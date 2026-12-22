const get=id=>document.getElementById(id)
const form=get('upload'),pick=get('pick'),drop=get('drop'),start=get('start')
let recent=[]
try{recent=JSON.parse(localStorage.getItem('qliptra.runs')||'[]').filter(item=>/^\/[a-f0-9]{32}$/.test(item.path))}catch{}
if(recent.length){
  get('clear').hidden=false
  get('clear').onclick=()=>{localStorage.removeItem('qliptra.runs');location.reload()}
}
for(const item of recent){
  const link=document.createElement('a'),action=document.createElement('span')
  link.href=item.path;link.className='run';link.textContent=item.name
  action.textContent='Open →';link.append(action);get('local').append(link)
  get('empty')?.remove()
}
function error(text){
  get('notice').hidden=!text;get('notice').textContent=text
  start.disabled=false;get('sending').hidden=true
}
pick.onchange=()=>{
  const file=pick.files[0]
  get('filename').textContent=file?.name||'Drop your file here'
  get('size').textContent=file?(file.size/1e6).toFixed(2)+' MB':'PDF, JPG or PNG · Up to 50 MB'
  get('browse').textContent=file?'Change file':'Choose file'
  const msg=file&&(!/\.(pdf|jpe?g|png)$/i.test(file.name)||!file.size||file.size>50000000)?'Choose a non-empty PDF, JPG or PNG up to 50 MB.':''
  pick.setCustomValidity(msg);error(msg)
}
drop.ondragover=e=>{e.preventDefault();drop.classList.add('over')}
drop.ondragleave=()=>drop.classList.remove('over')
drop.ondrop=e=>{
  e.preventDefault();drop.classList.remove('over')
  if(e.dataTransfer.files.length!==1)return error('Drop just one file at a time.')
  pick.files=e.dataTransfer.files;pick.onchange()
}
get('engine').onchange=e=>get('modeHint').textContent=e.target.value==='standard'?
  'Uses a reviewed edition when available. Track page progress and return with your run link.':
  'Reads your file from scratch. Review AI answers before export.'
form.onsubmit=e=>{
  e.preventDefault()
  if(start.disabled)return
  const data=new FormData(form),name=pick.files[0].name
  for(const field of ['pages','keys']){
    const v=data.get(field).replace(/\s+/g,'')
    if(v&&!/^\d+(-\d+)?(,\d+(-\d+)?)*$/.test(v))return error('Enter page numbers like 1-5, 8 or leave the field blank.')
    if(v&&v.split(',').some(range=>{
      const [a,b]=range.split('-').map(Number)
      return a<1||a>3000||b<a||b>3000
    }))return error('Start at page 1 and use increasing ranges, such as 3-7.')
    data.set(field,v)
  }
  error('');start.disabled=true
  const area=get('sending'),bar=area.querySelector('progress'),label=area.querySelector('span')
  area.hidden=false;label.textContent='Uploading…';bar.value=0
  const req=new XMLHttpRequest()
  req.open('POST','/')
  req.upload.onprogress=e=>{
    if(e.lengthComputable){bar.value=Math.floor(100*e.loaded/e.total);label.textContent='Uploading · '+bar.value+'%'}
  }
  req.upload.onload=()=>{bar.removeAttribute('value');label.textContent=data.get('engine')==='standard'?'Starting page extraction…':'Starting extraction…'}
  req.onerror=()=>error('Connection lost. Check your network and try again.')
  req.onload=()=>{
    const path=new URL(req.responseURL).pathname
    if(req.status!==200||!/^\/[a-f0-9]{32}$/.test(path))return error(({413:'File too large. Try a smaller chapter.',503:'Queue full. Try again in a few minutes.',400:'Check the file and page range. Use an unlocked PDF or image.'})[req.status]||'Could not start extraction. Please retry.')
    try{localStorage.setItem('qliptra.runs',JSON.stringify([{name,path},...recent].slice(0,8)))}catch{}
    location.assign(path)
  }
  req.send(data)
}
window.onpageshow=()=>error('')
