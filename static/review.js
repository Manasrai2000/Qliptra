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
    if(mode==='visualAI' && !['vision','vision count'].includes(q.method))return
    if(mode==='review' && q.approved && q.verification!=='review')return
    if(mode==='image' && !q.asset_ids.length && !q.visual)return
    if(mode==='sample' && !['sample','activity'].includes(q.verification))return
    if($('pageFilter').value && !q.pages.includes(Number($('pageFilter').value)))return
    if(![q.prompt,q.number,q.solution,q.section,...q.options.map(o=>o.text)].join(' ').toLowerCase().includes(needle))return
    const card=el('div',undefined,'card')
    const head=el('div',undefined,'line')
    const page=el('button','p. '+q.pages.join(', ')+'  ↗','source')
    page.type='button'
    page.onclick=()=>reveal(q.pages[0])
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
    field(card,'Question',q,'prompt',q)
    q.options.forEach(o=>field(card,'Option '+o.label,o,'text',q))
    if(q.answer_state!=='absent')card.append(el('p',q.answer_state+' · '+JSON.stringify(q.answer)))
    field(card,'Answer · verify before approval',q,'solution',q)
    const foot=el('div',undefined,'line')
    const approve=el('input')
    approve.type='checkbox'
    approve.checked=q.approved
    approve.onchange=()=>{
      if(approve.checked && q.verification==='review'){
        if(!q.solution.trim()){approve.checked=false;alert('Enter a checked answer first.');return}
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
  const pages=document.querySelectorAll('#viewer input[type=checkbox]')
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
