import automatic, teaching, jobs, coverage_checks, series, images
import answers, os, workbook
from flask import Flask,request,send_file,render_template,redirect,abort
import pymupdf as pdf, sqlite3,json,uuid,re,hashlib,subprocess,csv,io,zipfile,unicodedata
from pathlib import Path
import openpyxl,xlsxwriter
from PIL import Image
from pydantic import BaseModel
from typing import Literal

app=Flask(__name__)
app.config.update(MAX_FORM_MEMORY_SIZE=8000000,MAX_CONTENT_LENGTH=50000000,TRUSTED_HOSTS=['localhost','127.0.0.1'])
public=os.getenv('QLIPTRA_PUBLIC_HOST')
if public:app.config['TRUSTED_HOSTS'].append(public)
root=Path('runs').resolve()
root.mkdir(exist_ok=True)
def uid():return uuid.uuid4().hex
def sha(b):return hashlib.sha256(b).hexdigest()
def dump(x):return json.dumps(x,ensure_ascii=False)
def selection(s,n):
    out=set()
    for p in s.split(',') if s else []:
        a,*b=map(int,p.split('-'))
        if not 1<=a<=(b or [a])[0]<=n or len(b)>1:raise ValueError('Invalid pages')
        out.update(range(a,(b or [a])[0]+1))
    return sorted(out)
def db(folder):
    con=sqlite3.connect(folder/'history.db')
    con.execute('create table if not exists revisions(id integer primary key,data text)')
    return con
def save(folder,d):
    with db(folder) as c:c.execute('insert into revisions values(?,?)',(d['revision'],dump(d)))
def read(folder):
    return json.loads(db(folder).execute('select data from revisions order by id desc limit 1').fetchone()[0])
from recognition import lines,VERSION,engine_version
marker=r'^(?:(?:Q(?:uestion)?|प्रश्न)\s*\.?\s*(\d+)[.):]?|(\d+)[.)])\s*(?!\d*\.\d)'
def norm(x):return str(int(x)) if x.isdecimal() else x.casefold()
def parse(d):
    q=None
    scope=''
    chapter=''
    context=None
    exercise=''
    parent=None
    reading=False
    contexts=d.setdefault('contexts',[])
    keys=[]
    for r in d['sources']:
        if r.get('role')=='excluded':continue
        s=unicodedata.normalize('NFC',r.get('parsed',r['raw'])).strip()
        if q and q['pages'] and r['page']>q['pages'][-1]+1:
            q=parent=context=None
        if r.get('role')=='heading' and r['page'] not in d['document']['keys']:
            scope=s.casefold()
            q=parent=context=None
            continue
        if re.match(r'^(?:passage|read the (?:following )?passage|गद्यांश|अनुच्छेद)',s,re.I):
            context=dict(id=uid(),source_ids=[],text='',pages=[])
            contexts.append(context)
            q=None
            reading=True
        if reading and not re.match(marker,s,re.I) and not re.match(r'^\([क-हa-z]\)',s):
            r['role']='context'
            context['source_ids'].append(r['id'])
            context['text']=(context['text']+' '+s).strip()
            if r['page'] not in context['pages']:context['pages'].append(r['page'])
            continue
        reading=False
        if re.match(r'^(exercise|section|chapter|अभ्यास|अध्याय)\b',s,re.I):
            if re.match(r'^(chapter|अध्याय)',s,re.I):
                chapter=s.casefold()
                exercise=''
            if re.match(r'^(exercise|अभ्यास)',s,re.I):exercise=s.casefold()
            scope=' / '.join(dict.fromkeys(filter(None,[chapter,exercise,s.casefold()])))
            context=None
            parent=None
            q=None
            r['role']='heading'
            continue
        if r['page'] in d['document']['keys']:
            if r.get('role')=='heading':
                scope=chapter=exercise=''
                q=parent=context=None
                continue
            for n,l in re.findall(r'(\d+)\s*[.):-]\s*(.+?)(?=\s+\d+\s*[.):-]\s*|$)',s):
                keys.append((scope,n,l.strip('() '),r))
            continue
        s=workbook.normalize_hindi(s)
        if re.match(r'^\d+\s*[.,)]\s*(?:मौखिक|लिखित|बहु.?वैकल्पिक|नीचे दी गई)',s):
            scope=s[:55]
            r['role']='heading'
            q=None
            continue
        sub=re.match(r'^\(([क-हa-z]|[ivx]+)\)\s*(.*[?？])\s*$',s)
        if sub:
            q=dict(id=uid(),number=sub[1],section=scope,prompt='',options=[],pages=[],source_ids=[],answer=None,answer_state='absent',key_source=None,approved=False,asset_ids=[])
            d['questions'].append(q)
            q['parent_id']=parent
            s=sub[2]
        m=re.match(marker,s,re.I)
        if m and not re.match(r'^\d+\.\d',s):
            q=dict(id=uid(),number=m[1] or m[2],section=scope,prompt='',options=[],pages=[],source_ids=[],answer=None,answer_state='absent',key_source=None,approved=False,asset_ids=[])
            d['questions'].append(q);s=s[m.end():]
            parent=q['id']
        if not q:continue
        if re.match(r'^(?:example|solution|उदाहरण)\s*[:.\d]',s,re.I):
            r['role']='unresolved'
            q=None
            continue
        if context:q['context_id']=context['id']
        r['role']='question';q['source_ids'].append(r['id'])
        if r['page'] not in q['pages']:q['pages'].append(r['page'])
        a=re.search(r'(?:^|\s)(?:Ans(?:wer)?|उत्तर)\s*[.:]\s*(.+)',s,re.I)
        if a:keys.append((scope,q['number'],a[1].strip('() '),r));s=s[:a.start()]
        parts=re.split(r'(?:^|\s)(\([a-zA-Zक-ह0-9]\)|[A-Da-dक-घ][.)])\s*',s)
        for i in range(0,len(parts),2):
            if i:q['options'].append(dict(label=parts[i-1].strip('().'),text='',asset_ids=[]))
            obj,k=(q['options'][-1],'text') if q['options'] else (q,'prompt')
            obj[k]=(obj[k]+' '+parts[i]).strip()
    for sec,n,l,r in keys:
        matches=[q for q in d['questions'] if q['section']==sec and norm(q['number'])==norm(n)]
        if not sec and len({q['section'] for q in d['questions'] if norm(q['number'])==norm(n)})>1:
            matches=[]
        if len(matches)!=1:
            r.update(role='unresolved',warning='No unique exercise and question match for printed key')
            continue
        q=matches[0]
        if r['page'] in d['document']['keys']:r['role']='key'
        labels=[o['label'] for o in q['options'] if norm(o['label'])==norm(l)]
        if q['key_source'] or (q['options'] and len(labels)!=1):q.update(answer_state='conflict',answer=None)
        else:q.update(answer_state='printed',answer=labels or l)
        q['key_source']=r['id']
def ingest(data,pages='',keys='',columns=1,force=False,*,automatic_mode=False,folder=None,lang='eng+hin',profile=''):
    preset=series.get(profile)
    columns=preset.get('columns',columns)
    if lang not in ('eng+hin','hin+eng','hin','eng'):raise ValueError('Invalid OCR language')
    if len(data)>50000000 or not data.startswith((b'%PDF-',b'\x89PNG',b'\xff\xd8')):raise ValueError('Expected PDF, PNG or JPEG under 50 MB')
    doc=pdf.open(stream=data)
    if doc.needs_pass or not 1<=len(doc)<=3000:raise ValueError('Locked or invalid document')
    k=selection(keys,len(doc));p=selection(pages,len(doc)) or list(range(1,len(doc)+1))
    selected=sorted(set(p+k))
    if not selected:raise ValueError('Select at least one page')
    if len(selected)>100 or columns not in (0,1,2):raise ValueError('Select up to 100 pages and auto, 1 or 2 columns')
    if folder is None:
        folder=root/uid()
        folder.mkdir()
        if automatic_mode:(folder/'private').touch()
        (folder/'original').write_bytes(data)
    d=dict(schema_version='0.3',revision=1,document=dict(id=folder.name,sha256=sha(data),keys=k,columns=columns,force=force,dpi=240,lang=lang,reader=VERSION,pymupdf=pdf.VersionBind,ocr_engine=engine_version()),pages=[],questions=[],sources=[],assets=[],notes='')
    if preset:d['document']['layout_profile']=preset
    edition=None if automatic_mode or preset else workbook.load_edition(d)
    if edition:
        d['document'].update(edition=edition['title'],dpi=120,method='reviewed edition')
        (folder/'private').touch()
    def checkpoint(index,page):
        if (folder/'job.json').exists():
            tmp=folder/'page-progress.tmp'
            tmp.write_text(dump(dict(index=index,total=len(selected),page=page)))
            tmp.replace(folder/'page-progress.json')
    import time
    cache=folder/'checkpoints'
    cache.mkdir(exist_ok=True)
    config=sha(dump([{key:value for key,value in d['document'].items() if key!='id'},automatic_mode,'layout-v3',pdf.VersionBind]).encode())
    for index,n in enumerate(selected):
        checkpoint(index,n)
        saved=cache/f'{n}.json'
        image=folder/f'{n}.png'
        if saved.exists() and image.exists() and not edition:
            try:
                part=json.loads(saved.read_text())
                if part['config']==config and sha(image.read_bytes())==part['image']:
                    d['pages'].append(part['page'])
                    d['sources'].extend(part['sources'])
                    continue
            except (KeyError,ValueError,OSError):pass
        started=time.monotonic()
        offset=len(d['sources'])
        entry=dict(page=n,checked=False,error='')
        d['pages'].append(entry)
        try:
            page=doc[n-1]
            if page.rect.get_area()*12>35000000:raise ValueError('Page too large')
            entry.update(width=page.rect.width,height=page.rect.height)
            if edition:
                workbook.reviewed_page(folder,d,edition,page,entry)
            else:
                entry['legacy_hindi']=workbook.legacy_hindi(page)
                for r in lines(page,folder/f'{n}.png',columns,force,entry,lang,config):d['sources'].append(dict(r,page=n))
        except Exception as e:entry['error']=str(e)
        entry['seconds']=round(time.monotonic()-started,3)
        if not entry['error'] and not edition:
            jobs.write(saved,dict(config=config,page=entry,image=sha(image.read_bytes()),sources=d['sources'][offset:]))
        (folder/f'{n}.json').write_text(dump(entry))
    checkpoint(len(selected),selected[-1])
    if not edition:
        series.apply(preset,d['sources'])
        for page in d['pages']:
            group=[r for r in d['sources'] if r['page']==page['page']]
            if group and re.fullmatch(r'(?:answer keys?|answers|उत्तरमाला|उत्तर कुंजी)[: ]*',group[0]['raw'].strip(),re.I):
                if page['page'] not in d['document']['keys']:d['document']['keys'].append(page['page'])
                group[0]['role']='heading'
        parse(d)
        if automatic_mode:automatic.prepare(folder,d)
        else:workbook.link_visuals(folder,d)
    for q in d['questions']:teaching.tag(q)
    images.link(folder,d)
    coverage_checks.annotate(folder,d)
    save(folder,d)
    return d if automatic_mode else folder
class Option(BaseModel):
    label:str
    text:str
    asset_ids:list[str]=[]
class Question(BaseModel):
    id:str
    number:str
    section:str
    prompt:str
    pages:list[int]
    source_ids:list[str]
    options:list[Option]
    answer:str|list[str]|None
    answer_state:Literal['printed','absent','conflict']
    key_source:str|None
    approved:bool
    asset_ids:list[str]
    solution:str=''
    verification:Literal['checked','activity','sample','review','calculated','manual','pending']='pending'
    book_page:int|None=None
    question_type:str=''
    visual:bool=False
    activity:str=''
    bloom:str=''
    teacher_note:str=''
    method:str=''
    evidence:str=''
    model:str=''
    parent_id:str|None=None
    context_id:str|None=None
    language:str=''
    multiple:bool=False
    derived_from:list[str]=[]
    source_gap:str=''
def issues(d):
    errors=[]
    def flag(i,msg):
        page=locations.get(i,i if isinstance(i,int) else None)
        errors.append(dict(reference=i,page=page,issue=msg,code=re.sub('[^a-z]+','_',msg.lower()).strip('_')[:50]))
    locations={r['id']:r['page'] for r in d['sources']}
    locations.update({q['id']:q['pages'][0] for q in d['questions'] if q['pages']})
    src={r['id']:r for r in d['sources']}
    assets={a['id'] for a in d['assets']}
    pages={p['page'] for p in d['pages']}
    used={sid for c in d.get('contexts',[]) for sid in c['source_ids']};linked=set();seen=set();nums={}
    for p in d['pages']:
        if p.get('figure_candidates') and not p.get('figures_checked'):flag(p['page'],'Check possible figure owners')
        if p['error'] or not p['checked']:flag(p['page'],p['error'] or 'Check page')
    if not d['questions']:flag('chapter','No questions')
    for q in d['questions']:
        i=q['id'];a=q['answer'];labels=[o['label'] for o in q['options']]
        if q.get('verification')=='review':flag(i,'Resolve source ambiguity or inspect figure')
        if i in seen or not i:flag(i,'Duplicate or empty ID')
        seen.add(i)
        if not q['approved'] and q.get('verification')!='review':flag(i,'Compare with original')
        if not q['prompt'].strip() or not q['number'].strip() or not q['pages'] or set(q['pages'])-pages:flag(i,'Check prompt, number and pages')
        if len(set(map(norm,labels)))!=len(labels) or any(not o['label'] or not(o['text'] or o['asset_ids']) for o in q['options']):flag(i,'Check options')
        if q['answer_state']=='absent':
            if a is not None or q['key_source']:flag(i,'Remove answer or mark printed')
        elif q['answer_state']=='conflict' or not a or q['key_source'] not in src or (labels and (not isinstance(a,list) or a!=[l for l in labels if l in a])) or (not labels and not isinstance(a,str)):flag(i,'Check printed key / missing option')
        used.update(q['source_ids'])
        if q['key_source']:used.add(q['key_source'])
        linked.update(q['asset_ids'])
        for o in q['options']:linked.update(o['asset_ids'])
        if q['number'].isdecimal():
            n=int(q['number']);s=q['section']
            if s in nums and n!=nums[s]+1 and not q.get('source_gap','').strip():
                flag(i,f'Expected {nums[s]+1}, found {n}. Confirm the source gap or correct the number')
            nums[s]=n
    for r in src.values():
        if r.get('warning') and not r.get('reason'):flag(r['id'],r['warning'])
    if used-src.keys() or linked!=assets:flag('links','Check source and figure IDs')
    for i,r in src.items():
        if i not in used and r['role']!='heading' and not r.get('reason','').strip():flag(i,'Assign line or record exclusion')
    coverage_checks.checks(d,flag)
    return errors
def export(folder,mode):
    d=read(folder);errors=issues(d)
    if mode not in ('review','final') or mode=='final' and errors:raise ValueError('Final blocked. Resolve review issues first.')
    coverage_checks.refresh(d)
    if sha((folder/'original').read_bytes())!=d['document']['sha256']:raise ValueError('Original changed')
    d.update(mode=mode,snapshot_id=uid(),review=errors)
    if mode=='review':
        d['suggestions']=answers.report(folder)['items']
    for q in d['questions']:teaching.tag(q)
    d['teacher_guide']=teaching.guide(d['questions'])
    fields=('number','prompt','solution','question_type','visual','activity','teacher_note','evidence','verification','book_page','pages','asset_ids')
    question_rows=[{**{k:q.get(k) for k in fields},**q} for q in d['questions']]
    tables=dict(Questions=question_rows,Contexts=d.get('contexts',[]),Coverage=d.get('coverage',[]),TeacherGuide=d['teacher_guide'],Generated=d.get('generated',[]),Suggestions=d.get('suggestions',[]),Options=[dict(question_id=q['id'],order=j,**o) for q in d['questions'] for j,o in enumerate(q['options'],1)],Sources=d['sources'],Assets=d['assets'],Review=errors,Pages=d['pages'],Metadata=[{k:v for k,v in d.items() if not isinstance(v,list)}])
    x=io.BytesIO();book=xlsxwriter.Workbook(x,{'in_memory':True})
    head=book.add_format(dict(bg_color='#164E50',font_color='white',bold=True))
    body=book.add_format(dict(text_wrap=True,valign='top'))
    expected={};parts=[];images={}
    for name,rows in list(tables.items())+[('TextParts',parts)]:
        sh=book.add_worksheet(name);sh.freeze_panes(1,1)
        cols=list(dict.fromkeys(k for r in rows for k in r)) or ['id']
        matrix=[cols];expected[name]=matrix
        for j,k in enumerate(cols):
            sh.set_column(j,j,50 if k in ('prompt','text','raw','solution','teacher_note','expected','evidence') else 23)
            sh.write_string(0,j,k,head)
        for n,r in enumerate(rows,1):
            sh.set_row(n,98 if name=="Questions" else 65);line=[];matrix.append(line)
            for j,k in enumerate(cols):
                v=r.get(k);v='' if v is None else v if isinstance(v,str) else dump(v)
                if len(v)>15000:
                    for z in range(0,len(v),15000):parts.append(dict(sheet=name,row=n,field=k,part=z//15000,value=v[z:z+15000]))
                    v='See TextParts'
                line.append(v or None)
                if v and sh.write_string(n,j,v,body):raise ValueError('Excel write failed')
            if name=='Assets':
                data=(folder/(r['id']+'.png')).read_bytes()
                if sha(data)!=r['sha256']:raise ValueError('Broken figure')
                images[r['path']]=data
                sh.embed_image(n,len(cols),'crop.png',{'image_data':io.BytesIO(data)})
    book.close()
    wb=openpyxl.load_workbook(x,read_only=True)
    for name,m in expected.items():
        if [list(row[:len(m[0])]) for row in wb[name].values]!=m:raise ValueError('Excel mismatch '+name)
    restored={}
    for sheet,row,field,part,value in list(wb['TextParts'].values)[1:]:
        restored.setdefault((sheet,int(row),field),[]).append((int(part),value))
    for (sheet,row,field),chunks in restored.items():
        original=tables[sheet][row-1][field]
        if ''.join(v for _,v in sorted(chunks))!=(original if isinstance(original,str) else dump(original)):
            raise ValueError('Long text reconstruction failed')
    with zipfile.ZipFile(x) as f:
        if {sha(f.read(k)) for k in f.namelist() if k.startswith('xl/media/')}!={sha(b) for b in images.values()}:raise ValueError('Image mismatch')
    raw=dump(d)
    if json.loads(raw)!=d:raise ValueError('JSON mismatch')
    target=folder/(mode+'-'+d['snapshot_id']+'.zip')
    with zipfile.ZipFile(target.with_suffix('.tmp'),'w',8) as f:
        for k,v in dict(images,**{'chapter.json':raw,'chapter.xlsx':x.getvalue()}).items():f.writestr(k,v)
    with zipfile.ZipFile(target.with_suffix('.tmp')) as archive:
        if archive.testzip() or json.loads(archive.read('chapter.json'))!=d or archive.read('chapter.xlsx')!=x.getvalue():
            raise ValueError('Archive verification failed')
        for asset in d['assets']:
            if sha(archive.read(asset['path']))!=asset['sha256']:raise ValueError('Asset mismatch')
    target.with_suffix('.tmp').replace(target)
    return target
@app.before_request
def protect():
    if request.method=='POST':
        expected='https://'+public if public and request.host==public else request.host_url.rstrip('/')
        if request.headers.get('Origin',expected)!=expected:abort(403)
@app.errorhandler(ValueError)
def invalid(e):return str(e),400,{'Content-Type':'text/plain; charset=utf-8'}
@app.route('/',methods=['GET','POST'])
def home():
    if request.method=='POST':
        f=request.form
        if f.get('engine') in ('automatic','standard'):
            data=request.files['file'].read()
            if not data.startswith((b'%PDF-',b'\x89PNG',b'\xff\xd8')):raise ValueError('Upload a PDF, PNG or JPEG')
            folder=root/uid()
            folder.mkdir(mode=0o700)
            (folder/'private').touch()
            (folder/'original').write_bytes(data)
            settings=dict(pages=f['pages'],keys=f['keys'],columns=int(f['columns']),force='force' in f,profile=f.get('profile',''),lang=f.get('lang','eng+hin'))
            if not jobs.submit(folder,save,settings,auto=f['engine']=='automatic'):
                (folder/'original').unlink()
                (folder/'private').unlink()
                folder.rmdir()
                return 'Queue full. Please retry shortly.',503
            return redirect('/'+folder.name)
        folder=ingest(request.files['file'].read(),f['pages'],f['keys'],int(f['columns']),'force' in f)
        if 'generate' in f and not (folder/'private').exists() and not answers.start(folder,read(folder)):
            return redirect('/'+folder.name+'?busy=1')
        return redirect('/'+folder.name)
    return render_template('index.html',profiles=series.catalog(),runs=sorted((r for r in root.glob('*/history.db') if not (r.parent/'private').exists()),key=lambda p:-p.stat().st_mtime))
@app.route('/<rid>',methods=['GET','POST'])
def review(rid):
    folder=root/rid
    if not re.fullmatch('[a-f0-9]{32}',rid) or not folder.is_dir():abort(404)
    if request.method=='GET' and request.args.get('progress')=='suggestions':
        result=answers.report(folder)
        return dict(state=result['state'],complete=len(result['items']),total=result.get('total',0)),200,{'Cache-Control':'no-store'}
    job=jobs.status(folder)
    if request.method=='GET' and request.args.get('progress')=='job' and (not job or job['state']=='done'):
        return '',204,{'Cache-Control':'no-store'}
    if job and job['state']!='done':
        if request.method=='POST':
            if job['state'] in ('failed','interrupted') and 'resume' in request.form and (folder/'settings.json').exists():
                if jobs.resume(folder,save):return redirect('/'+rid)
            abort(409)
        partial=(folder/'history.db').is_file() and job['state']!='extracting'
        if partial and request.args.get('mode')=='review':
            return send_file(export(folder,'review'),as_attachment=True)
        return render_template('job.html',job=job,partial=partial,retry=(folder/'settings.json').exists())
    d=read(folder)
    for q in d['questions']:teaching.tag(q)
    if request.method=='POST':
        f=request.form
        if int(f['rev'])!=d['revision']:abort(409)
        if 'generate' in f:
            if answers.report(folder)['state']=='done':return redirect('/'+rid)
            return redirect('/'+rid+('' if answers.start(folder,d) else '?busy=1'))
        elapsed=max(0,min(86400,int(f.get('review_seconds') or 0)))
        d['document']['review_seconds']=d['document'].get('review_seconds',0)+elapsed
        old=[Question.model_validate(q).model_dump() for q in d['questions']]
        old_by_id={q["id"]:q for q in old}
        qs=[Question.model_validate({**old_by_id.get(q.get("id"),{}),**q}).model_dump() for q in json.loads(f["questions"])]
        for q in qs:
            if q['id'] not in old_by_id and any(x not in old_by_id for x in q['derived_from']):
                raise ValueError('Save the previous split or merge before editing its structure again')
            if not q['id']:q['id']=uid()
            teaching.tag(q)
        d.update(questions=qs,notes=f['notes'],revision=d['revision']+1)
        for r in d['sources']:r['reason']=f.get(r['id'],r.get('reason',''))
        if f.get('crop'):
            p,x,y,w,h=map(int,f['crop'].split(','))
            im=Image.open(folder/f'{p}.png')
            if not (0<=x<w<=im.width and 0<=y<h<=im.height):raise ValueError('Invalid crop')
            i=uid();path=folder/(i+'.png');im.crop((x,y,w,h)).save(path)
            d['assets'].append(dict(id=i,page=p,bounds_px=[x,y,w,h],path='assets/'+i+'.png',sha256=sha(path.read_bytes())))
            if f.get('crop_index'):
                index=int(f['crop_index'])
                if not 0<=index<len(qs) or p not in qs[index]['pages']:raise ValueError('Choose a source page belonging to this question')
                qs[index]['asset_ids'].append(i)
                qs[index]['verification']='review'
        d['assets']=[a for a in d['assets'] if 'remove'+a['id'] not in f]
        previous=old_by_id
        for q in qs:
            before=previous.get(q['id'])
            if not before or dict(before,approved=False)!=dict(q,approved=False):
                q['approved']=False
                if q['verification']!='review':q['verification']='manual'
            if q['verification']=='review':q['approved']=False
            if before and before['prompt']!=q['prompt']:
                q['evidence']=''
                q['method']='manual edit'
            if before and before['solution']!=q['solution']:q['method']='manual edit'
        changed={q['id'] for q in qs if q['id'] not in previous or
                 dict(previous[q['id']],approved=False)!=dict(q,approved=False)}
        changed.update(set(previous)-{q['id'] for q in qs})
        shared={a for q in old+qs if q['id'] in changed for a in q['asset_ids']+[a for o in q['options'] for a in o['asset_ids']]}
        impacted={q['context_id'] for q in old+qs if q['id'] in changed and q.get('context_id')}
        for q in qs:
            if q.get('context_id') in impacted or q.get('parent_id') in changed or shared.intersection(q['asset_ids']+[a for o in q['options'] for a in o['asset_ids']]):
                q['approved']=False
                changed.add(q['id'])
        touched={page for q in qs if previous.get(q['id']) is None or
                 dict(previous[q['id']],approved=False)!=dict(q,approved=False)
                 for page in q['pages']}
        touched.update(page for q in old+qs if q['id'] in changed for page in q['pages'])
        for r in d['sources']:
            if r['role'] not in ('context','heading','key'):
                r['role']='question' if any(r['id'] in q['source_ids'] for q in qs) else 'excluded' if r.get('reason') else 'unresolved'
        coverage_checks.refresh(d)
        for p in d['pages']:
            if p.get('figure_candidates'):
                p['figures_checked']='figures'+str(p['page']) in f and p['page'] not in touched
            p['checked']='page'+str(p['page']) in f and p['page'] not in touched
        if 'answer_review' in f:
            accepted=[]
            for item in answers.report(folder)['items']:
                key=item['id']
                if 'accept_'+key not in f:continue
                text=f.get('answer_'+key,'').strip()
                if not text or len(text)>1000:raise ValueError('Check accepted answer length')
                accepted.append(dict(item,answer=text,approved=True))
            d['generated']=accepted
        if f.get('retry_page'):
            retry_page(folder,d,int(f['retry_page']))
        save(folder,d);return redirect('/'+rid)
    if 'image' in request.args:
        i=request.args['image']
        if not re.fullmatch('[a-f0-9]+',i):abort(404)
        return send_file(folder/(i+'.png'))
    if 'mode' in request.args:return send_file(export(folder,request.args['mode']),as_attachment=True)
    return render_template('index.html',d=d,types=teaching.TYPES,ai=answers.report(folder),accepted={a['id']:a['answer'] for a in d.get('generated',[])},errors=issues(d),questions=json.dumps(d['questions'],ensure_ascii=False,indent=2))


def retry_page(folder,d,n):
    """Recover a failed page in isolation. Never rewrite neighbouring reviews."""
    import tempfile,shutil
    entry=next((p for p in d['pages'] if p['page']==n and p['error']),None)
    if not entry:raise ValueError('Only failed pages can be retried here')
    data=(folder/'original').read_bytes()
    cfg=d['document']
    if sha(data)!=cfg['sha256']:raise ValueError('Original changed')
    if any(n in q['pages'] for q in d['questions']):
        raise ValueError('Page has linked questions. Check references before retrying.')
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        stage=Path(tmp)
        (stage/'original').write_bytes(data)
        # Only reuse this document's completed OCR crops. Keep page retries isolated.
        regions=folder/'checkpoints'/'regions'
        if regions.exists():
            (stage/'checkpoints').mkdir()
            (stage/'checkpoints'/'regions').symlink_to(regions.resolve(),target_is_directory=True)
        ingest(data,str(n),str(n) if n in cfg['keys'] else '',cfg['columns'],cfg['force'],
               automatic_mode=cfg.get('method')=='fresh automatic',folder=stage,
               profile=cfg.get('layout_profile',{}).get('name',''),lang=cfg['lang'])
        part=read(stage)
        if part['pages'][0]['error']:raise ValueError(part['pages'][0]['error'])
        entry.update(part['pages'][0],checked=False)
        for path in stage.glob('*.png'):shutil.copyfile(path,folder/path.name)
        d['sources']=[s for s in d['sources'] if s['page']!=n]+part['sources']
        for q in part['questions']:q.update(verification='review',approved=False)
        for key in ['questions','contexts','assets']:d.setdefault(key,[]).extend(part.get(key,[]))
        d['questions'].sort(key=lambda q:q['pages'][0])
        d['sources'].sort(key=lambda r:r['page'])
        coverage_checks.refresh(d)
