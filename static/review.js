const $ = id => document.getElementById(id)
const editor = $('editor')
let rows = JSON.parse(editor.value)
let dirty = false
const form = editor.form
function sync() {
  reviewProgress()
  editor.value = JSON.stringify(rows,null,2)
  dirty = true
  $('save').textContent='Save changes'
}
function el(tag,text,cls) {
  const node=document.createElement(tag)
  if(text!==undefined)node.textContent=text
  if(cls)node.className=cls
  return node
}
function reveal(page) {
  const node=$('page-'+page)
  if(node)$('viewer').scrollTop=node.offsetTop-12
}
function field(card,name,obj,key,question) {
  const label=el('label',name)
  const input=el('textarea')
  input.value=obj[key]||''
  input.rows=key==='prompt'?3:2
  input.oninput=()=>{
    obj[key]=input.value
    question.approved=false
    if(question.verification!=='review')question.verification='manual'
    card.querySelector('[type=checkbox]').checked=false
    card.querySelector('.state').textContent='Save & recheck'
    sync()
  }
  label.append(input)
  card.append(label)
}
function render(){
  const list=$('cards')
  list.replaceChildren()
  const mode=$('filter').value
  const needle=$('search').value.toLowerCase().trim()
  rows.forEach((q,i)=>{
    if($('typeFilter').value && q.question_type!==$('typeFilter').value)return
    if(mode==='missing' && (q.solution||q.answer))return
    if(mode==='visualAI' && !String(q.method).startsWith('vision'))return
    if(mode==='review' && q.approved && q.verification!=='review')return
    if(mode==='image' && !q.asset_ids.length && !q.visual)return
    if(mode==='sample' && !['sample','activity'].includes(q.verification))return
    if($('pageFilter').value && !q.pages.includes(Number($('pageFilter').value)))return
    if(![q.prompt,q.number,q.solution,q.section,...q.options.map(o=>o.text)].join(' ').toLowerCase().includes(needle))return
    const card=el('div',undefined,'card')
    const head=el('div',undefined,'line')
    const page=el('button','p. '+q.pages.join(', ')+'  ↗','source')
    page.type='button'
    page.onclick=()=>{
      reveal(q.pages[0])
      document.querySelectorAll('.region').forEach(r=>r.classList.toggle('selected',q.source_ids.includes(r.dataset.id)))
    }
    head.append(page,el('b',q.number),el('span',q.approved?q.verification||'Approved':'Review','state'))
    card.append(head)
    const kind=$('typeFilter').cloneNode(true)
    kind.removeAttribute('id')
    kind.options[0].text='Auto classification'
    kind.value=q.question_type||''
    kind.onchange=()=>{
      q.question_type=kind.value
      q.approved=false
      card.querySelector('input[type=checkbox]').checked=false
      card.querySelector('.state').textContent='Save & recheck'
      sync()
    }
    const tags=el('div',undefined,'line')
    tags.append(kind,el('small',[q.bloom,q.activity,q.method].filter(Boolean).join(' · ')))
    card.append(tags)
    if(q.context_id){
      const ctx=document.getElementById('ctx-'+q.context_id)
      if(ctx)card.append(el('p',ctx.textContent,'guide'))
    }
    if(q.section && q.section!==q.prompt)card.append(el('small',q.section))
    if(q.teacher_note)card.append(el('p',q.teacher_note,'guide'))
    if(q.evidence)card.append(el('p','AI evidence · '+q.evidence,'guide'))
    card.onfocusin=()=>reveal(q.pages[0])
    for(const id of q.asset_ids){
      const a=el('a')
      a.href='?image='+encodeURIComponent(id)
      a.target='_blank'
      const img=el('img')
      img.loading='lazy'
      img.alt='Source crop'
      img.src=a.href
      a.append(img)
      card.append(a)
    }
    if(q.source_gap)card.append(el('small','Source gap · '+q.source_gap))
    field(card,'Question',q,'prompt',q)
    q.options.forEach(o=>{
      field(card,'Option '+o.label,o,'text',q)
      for(const id of o.asset_ids||[]){
        const preview=el('img')
        preview.alt='Option '+o.label
        preview.loading='lazy'
        preview.src='?image='+encodeURIComponent(id)
        card.append(preview)
      }
    })
    if(q.answer_state!=='absent')card.append(el('p',q.answer_state+' · '+JSON.stringify(q.answer)))
    field(card,'Answer · verify before approval',q,'solution',q)
    const foot=el('div',undefined,'line')
    const approve=el('input')
    approve.type='checkbox'
    approve.checked=q.approved
    approve.onchange=()=>{
      if(approve.checked && q.verification==='review'){
        if(!q.solution.trim()&&!confirm('Keep this question without a generated solution?')){approve.checked=false;return}
        if(!confirm('Resolve this flag and save the answer for a second check?')){approve.checked=false;return}
        q.verification='manual'
        approve.checked=false
      }
      q.approved=approve.checked
      card.querySelector('.state').textContent=q.approved?'Approved':'Review'
      sync()
    }
    const label=el('label')
    label.append(approve,document.createTextNode(' Checked'))
    const attach=el('button','Crop for this question','source')
    attach.type='button'
    attach.onclick=()=>{
      $('crop').value=''
      $('cropIndex').value=i
      $('cropHint').textContent='Selected '+q.number+' · Click top left and bottom right on the source, then save.'
      reveal(q.pages[0])
    }
    foot.append(label,attach)
    editTools(card,q,i)
    card.append(foot)
    list.append(card)
  })
  $('count').textContent=list.childElementCount+' / '+rows.length
  if(!list.childElementCount)list.append(el('p','No matching questions. Change the filter or add a question.'))
}
function add(){
  const p=Number($('pageFilter').value||$('pageFilter').options[1].value)
  rows.unshift({id:'',number:'New',section:'',prompt:'',pages:[p],source_ids:[],options:[],answer:null,answer_state:'absent',key_source:null,asset_ids:[],approved:false,solution:'',verification:'pending'})
  $('typeFilter').value=$('filter').value=$('search').value=''
  $('cropIndex').value=''
  sync();render()
  $('cards').querySelector('textarea').focus()
}
function cropPoint(img,e,p){
  const a=$('crop').value.split(',')
  const start=a.length===3&&Number(a[0])===p
  $('crop').value=(start?$('crop').value:p)+','+Math.round(e.offsetX*img.naturalWidth/img.width)+','+Math.round(e.offsetY*img.naturalHeight/img.height)
  $('cropHint').textContent=start?'Crop ready. Save to attach.':'Choose the opposite corner.'
}
editor.onchange=()=>{
  try{
    const next=JSON.parse(editor.value)
    if(!Array.isArray(next))throw Error()
    rows=next;render();sync()
  }catch{alert('Check the JSON before saving.')}
}
for(const id of ['filter','search','pageFilter','typeFilter'])$(id).oninput=()=>{
  if(id==='pageFilter')reveal(Number($('pageFilter').value))
  render()
}
$('zoom').onclick=()=>$('viewer').classList.toggle('zoomed')
form.addEventListener('input',()=>{dirty=true})
form.onsubmit=()=>{dirty=false}
window.onbeforeunload=e=>{if(dirty){e.preventDefault();e.returnValue=''}}
render()

function reviewProgress(){
  const pages=document.querySelectorAll('#viewer input[name^=page]')
  const checked=Array.from(pages).filter(p=>p.checked).length
  const approved=rows.filter(q=>q.approved).length
  const meter=$('reviewMeter')
  const bar=meter.querySelector('progress')
  bar.max=Math.max(1,rows.length+pages.length)
  bar.value=checked+approved
  bar.setAttribute('aria-label','Pages checked and questions approved')
  meter.querySelector('span').textContent=checked+' / '+pages.length+' pages checked · '+approved+' / '+rows.length+' approved'
}
form.addEventListener('change',reviewProgress)
reviewProgress()

function action(text,fn){
  const btn=el('button',text,'source')
  btn.type='button'
  btn.onclick=fn
  return btn
}
function rework(q){
  q.approved=false
  q.verification='review'
  sync()
  render()
}
function replaceRows(index,count,parts){
  const old=rows.slice(index,index+count)
  const ids=old.map(q=>q.id).filter(Boolean)
  if(ids.length!==count)return alert('Save new questions before restructuring them.')
  if($('cropIndex').value!=='')return alert('Save or clear your current crop first.')
  for(const p of parts){
    Object.assign(p,{id:crypto.randomUUID().replaceAll('-',''),derived_from:ids,approved:false,
      verification:'review',solution:'',method:'manual edit',answer:null,answer_state:'absent',key_source:null,evidence:''})
    if(ids.includes(p.parent_id))p.parent_id=null
  }
  rows.splice(index,count,...parts)
  for(const r of rows)if(ids.includes(r.parent_id)){
    r.parent_id=parts[0].id
    r.approved=false
  }
  sync()
  render()
}
function editTools(card,q,i){
  const tools=el('details')
  tools.append(el('summary','Structure, choices & printed key'))
  const line=el('div',undefined,'line')
  line.append(action('Split question',()=>{
    const pos=card.querySelector('textarea').selectionStart
    const a=q.prompt.slice(0,pos).trim(),b=q.prompt.slice(pos).trim()
    if(!a||!b)return alert('Place the cursor where the second question begins in the Question field.')
    if(!confirm('Split at the cursor? Choices move to the second question. Recheck both answers and source links.'))return
    const first=structuredClone(q),second=structuredClone(q)
    first.prompt=a;first.options=[]
    second.prompt=b;second.number=q.number+'b'
    replaceRows(i,1,[first,second])
  }))
  if(i+1<rows.length)line.append(action('Merge with next',()=>{
    const next=rows[i+1]
    if(next.context_id && q.context_id && q.context_id!==next.context_id)return alert('These questions use different passages.')
    if(!confirm('Merge with '+next.number+' — '+next.prompt.slice(0,100)+'? Recheck the combined question and enter its answer again.'))return
    const merged=structuredClone(q)
    for(const k of ['source_ids','asset_ids','pages'])merged[k]=[...new Set([...q[k],...next[k]])]
    merged.context_id=q.context_id||next.context_id||null
    merged.prompt+=' '+next.prompt
    merged.options.push(...next.options)
    replaceRows(i,2,[merged])
  }))
  line.append(action('Edit number',()=>{
    const v=prompt('Printed label',q.number)
    if(v?.trim()){q.number=v.trim();rework(q)}
  }),action('Add choice',()=>{
    const label=prompt('Original option label')
    if(label?.trim()){q.options.push({label:label.trim(),text:'',asset_ids:[]});rework(q)}
  }))
  for(const o of q.options)line.append(action('Edit '+o.label,()=>{
    const v=prompt('Label, or leave blank to remove this option',o.label)
    if(v===null)return
    if(v.trim())o.label=v.trim()
    else if(confirm('Remove this choice?'))q.options.splice(q.options.indexOf(o),1)
    else return
    rework(q)
  }))
  line.append(action('Source gap',()=>{
    const v=prompt('Explain skipped or repeated numbering as printed on the page',q.source_gap||'')
    if(v!==null){q.source_gap=v;rework(q)}
  }))
  if(q.key_source)line.append(action('Remove printed key',()=>{
    if(!confirm('Unlink the printed answer? The original source will remain available.'))return
    Object.assign(q,{answer:null,answer_state:'absent',key_source:null})
    rework(q)
  }))
  if(q.asset_ids.length && q.options.length)line.append(action('Link figure to choice',()=>{
    const label=prompt('Which option label should use this figure?')
    const option=q.options.find(o=>o.label===label)
    if(!option)return
    const asset=q.asset_ids.length===1?q.asset_ids[0]:prompt('Copy the figure ID to use\n'+q.asset_ids.join('\n'))
    if(!q.asset_ids.includes(asset))return
    option.asset_ids=[...new Set([...(option.asset_ids||[]),asset])]
    rework(q)
  }))
  tools.append(line,el('small','To split, place the cursor inside the question first. Merging uses the next record in document order, including filtered rows.'))
  card.append(tools)
}
function addSource(button){
  const p=Number(button.dataset.page)
  $('pageFilter').value=String(p)
  add()
  const q=rows[0]
  q.source_ids=[button.dataset.id]
  q.prompt=button.parentElement.querySelector('.raw').textContent
  q.verification='review'
  sync();render()
}

async function refreshSuggestions(){
  try{
    const res=await fetch('?progress=suggestions',{cache:'no-store'})
    if(!res.ok)throw Error()
    const data=await res.json()
    const bar=$('aiProgress')
    if(data.total){bar.max=data.total;bar.value=data.complete}
    $('aiStatus').textContent=data.complete+' / '+data.total+' prompts processed · '+data.state
    if(data.state!=='running'){
      if(!dirty)location.reload()
      else $('aiStatus').textContent+=' · Save changes to see the results.'
      return
    }
  }catch{$('aiStatus').textContent='Connection lost. Retrying…'}
  setTimeout(refreshSuggestions,2500)
}
if($('aiProgress'))refreshSuggestions()

// Count only foreground review time, stopping after a minute of inactivity.
let lastActivity=Date.now()
for(const name of ['pointerdown','keydown','wheel','touchstart']){
  window.addEventListener(name,()=>{lastActivity=Date.now()},{passive:true})
}
setInterval(()=>{
  if(!document.hidden&&document.hasFocus()&&Date.now()-lastActivity<60000){
    $('reviewSeconds').value=Number($('reviewSeconds').value)+1
  }
},1000)
