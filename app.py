import automatic, teaching, jobs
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
def lines(page,path,columns,force):
    pix=page.get_pixmap(dpi=240 if page.parent.is_pdf else round(page.get_image_info()[0]["width"]*72/page.rect.width))
    pix.save(str(path))
    legacy=workbook.legacy_hindi(page)
    force=force or legacy
    words=page.get_text('words')
    sx,sy=page.rect.width/pix.width,page.rect.height/pix.height
    rows=[]
    for w in words:
        box=pdf.Rect(w[:4])*page.rotation_matrix
        if w[4].strip() and '�' not in w[4] and not force:rows.append([*box,w[4],'native',None])
    if not rows or page.get_images() or len(rows)<len(words):
        t=subprocess.run(['tesseract',str(path),'stdout','-l','hin' if legacy else 'eng+hin','--psm','6','tsv'],capture_output=True,timeout=120,check=True)
        for w in csv.DictReader(io.StringIO(t.stdout.decode()),delimiter='\t',quoting=csv.QUOTE_NONE):
            if not w['text'].strip():continue
            x,y,a,b=[int(w[k]) for k in ('left','top','width','height')]
            if any(r[0]<=(x+a/2)*sx<=r[2] and r[1]<=(y+b/2)*sy<=r[3] for r in rows):continue
            rows.append([x*sx,y*sy,(x+a)*sx,(y+b)*sy,w['text'],'ocr',float(w['conf'])])
    out=[]
    for col in range(columns):
        groups=[]
        for r in sorted(rows,key=lambda r:r[1]+r[3]):
            if columns==2 and int(r[0]>=page.rect.width/2)!=col:continue
            if not groups or abs(sum(r[1:4:2])-sum(groups[-1][0][1:4:2]))>max(5,r[3]-r[1]):groups.append([])
            groups[-1].append(r)
        for g in groups:
            g.sort()
            out.append(dict(id=uid(),raw=' '.join(r[4] for r in g),words=g,bounds=[f(r[i] for r in g) for i,f in enumerate([min,min,max,max])],role='unresolved'))
    return out
marker=r'^(?:(?:Q(?:uestion)?|प्रश्न)\s*\.?\s*(\d+)[.):]?|(\d+)[.)])\s*(?!\d*\.\d)'
def norm(x):return str(int(x)) if x.isdecimal() else x.casefold()
def parse(d):
    q=None
    scope=''
    keys=[]
    for r in d['sources']:
        s=unicodedata.normalize('NFC',r['raw']).strip()
        if re.match(r'^(exercise|section|chapter|अभ्यास|अध्याय)\b',s,re.I):
            scope=s.casefold();q=None;r['role']='heading';continue
        if r['page'] in d['document']['keys']:
            for n,l in re.findall(r'(\d+)\s*[.):-]\s*\(?([A-Za-zक-ह])\)?',s):keys.append((scope,n,l,r))
            continue
        s=workbook.normalize_hindi(s)
        if re.match(r'^\d+\s*[.,)]\s*(?:मौखिक|लिखित|बहु.?वैकल्पिक|नीचे दी गई)',s):
            scope=s[:55]
            r['role']='heading'
            q=None
            continue
        sub=re.match(r'^\(([क-ह])\)\s*(.*[?？])\s*$',s)
        if sub:
            q=dict(id=uid(),number=sub[1],section=scope,prompt='',options=[],pages=[],source_ids=[],answer=None,answer_state='absent',key_source=None,approved=False,asset_ids=[])
            d['questions'].append(q)
            s=sub[2]
        m=re.match(marker,s,re.I)
        if m and not re.match(r'^\d+\.\d',s):
            q=dict(id=uid(),number=m[1] or m[2],section=scope,prompt='',options=[],pages=[],source_ids=[],answer=None,answer_state='absent',key_source=None,approved=False,asset_ids=[])
            d['questions'].append(q);s=s[m.end():]
        if not q:continue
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
        if len(matches)!=1:continue
        q=matches[0]
        if r['page'] in d['document']['keys']:r['role']='key'
        labels=[o['label'] for o in q['options'] if norm(o['label'])==norm(l)]
        if q['key_source'] or (q['options'] and len(labels)!=1):q.update(answer_state='conflict',answer=None)
        else:q.update(answer_state='printed',answer=labels or l)
        q['key_source']=r['id']
def ingest(data,pages='',keys='',columns=1,force=False,*,automatic_mode=False,folder=None):
    if len(data)>50000000 or not data.startswith((b'%PDF-',b'\x89PNG',b'\xff\xd8')):raise ValueError('Expected PDF, PNG or JPEG under 50 MB')
    doc=pdf.open(stream=data)
    if doc.needs_pass or not 1<=len(doc)<=3000:raise ValueError('Locked or invalid document')
    k=selection(keys,len(doc));p=selection(pages,len(doc)) or list(range(1,len(doc)+1))
    selected=sorted(set(p+k))
    if len(selected)>100 or columns not in (1,2):raise ValueError('Select up to 100 pages and 1 or 2 columns')
    if folder is None:
        folder=root/uid()
        folder.mkdir()
        if automatic_mode:(folder/'private').touch()
        (folder/'original').write_bytes(data)
    d=dict(schema_version='0.2',revision=1,document=dict(id=folder.name,sha256=sha(data),keys=k,columns=columns,force=force,dpi=240,lang='eng+hin'),pages=[],questions=[],sources=[],assets=[],notes='')
    edition=None if automatic_mode else workbook.load_edition(d)
    if edition:
        d['document'].update(edition=edition['title'],dpi=120,method='reviewed edition')
        (folder/'private').touch()
    def checkpoint(index,page):
        if automatic_mode and (folder/'job.json').exists():
            tmp=folder/'page-progress.tmp'
            tmp.write_text(dump(dict(index=index,total=len(selected),page=page)))
            tmp.replace(folder/'page-progress.json')
    for index,n in enumerate(selected):
        checkpoint(index,n)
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
                for r in lines(page,folder/f'{n}.png',columns,force):d['sources'].append(dict(r,page=n))
        except Exception as e:entry['error']=str(e)
        (folder/f'{n}.json').write_text(dump(entry))
    checkpoint(len(selected),selected[-1])
    if not edition:
        parse(d)
        if automatic_mode:automatic.prepare(folder,d)
        else:workbook.link_visuals(folder,d)
    for q in d['questions']:teaching.tag(q)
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
def issues(d):
    errors=[]
    def flag(i,msg):errors.append(dict(reference=i,issue=msg))
    src={r['id']:r for r in d['sources']}
    assets={a['id'] for a in d['assets']}
    pages={p['page'] for p in d['pages']}
    used=set();linked=set();seen=set();nums={}
    for p in d['pages']:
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
            if s in nums and n!=nums[s]+1 and not d['notes'].strip():flag(i,'Check numbering and document source gaps')
            nums[s]=n
    if used-src.keys() or linked!=assets:flag('links','Check source and figure IDs')
    for i,r in src.items():
        if i not in used and r['role']!='heading' and not r.get('reason','').strip():flag(i,'Assign line or record exclusion')
    return errors
def export(folder,mode):
    d=read(folder);errors=issues(d)
    if mode not in ('review','final') or mode=='final' and errors:raise ValueError('Final blocked. Resolve review issues first.')
    d.update(mode=mode,snapshot_id=uid(),review=errors)
    if mode=='review':
        d['suggestions']=answers.report(folder)['items']
    for q in d['questions']:teaching.tag(q)
    d['teacher_guide']=teaching.guide(d['questions'])
    fields=('number','prompt','solution','question_type','visual','activity','teacher_note','evidence','verification','book_page','pages','asset_ids')
    question_rows=[{**{k:q.get(k) for k in fields},**q} for q in d['questions']]
    tables=dict(Questions=question_rows,TeacherGuide=d['teacher_guide'],Generated=d.get('generated',[]),Suggestions=d.get('suggestions',[]),Options=[dict(question_id=q['id'],order=j,**o) for q in d['questions'] for j,o in enumerate(q['options'],1)],Sources=d['sources'],Assets=d['assets'],Review=errors,Pages=d['pages'],Metadata=[{k:v for k,v in d.items() if not isinstance(v,list)}])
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
    with zipfile.ZipFile(x) as f:
        if {sha(f.read(k)) for k in f.namelist() if k.startswith('xl/media/')}!={sha(b) for b in images.values()}:raise ValueError('Image mismatch')
    raw=dump(d)
    if json.loads(raw)!=d:raise ValueError('JSON mismatch')
    target=folder/(mode+'-'+d['snapshot_id']+'.zip')
    with zipfile.ZipFile(target.with_suffix('.tmp'),'w',8) as f:
        for k,v in dict(images,**{'chapter.json':raw,'chapter.xlsx':x.getvalue()}).items():f.writestr(k,v)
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
        if f.get('engine')=='automatic':
            data=request.files['file'].read()
            if not data.startswith((b'%PDF-',b'\x89PNG',b'\xff\xd8')):raise ValueError('Upload a PDF, PNG or JPEG')
            folder=root/uid()
            folder.mkdir(mode=0o700)
            (folder/'private').touch()
            (folder/'original').write_bytes(data)
            settings=dict(pages=f['pages'],keys=f['keys'],columns=int(f['columns']),force='force' in f)
            if not jobs.submit(folder,save,settings):
                (folder/'original').unlink()
                (folder/'private').unlink()
                folder.rmdir()
                return 'Queue full. Please retry shortly.',503
            return redirect('/'+folder.name)
        folder=ingest(request.files['file'].read(),f['pages'],f['keys'],int(f['columns']),'force' in f)
        if 'generate' in f and not (folder/'private').exists() and not answers.start(folder,read(folder)):
            return redirect('/'+folder.name+'?busy=1')
        return redirect('/'+folder.name)
    return render_template('index.html',runs=sorted((r for r in root.glob('*/history.db') if not (r.parent/'private').exists()),key=lambda p:-p.stat().st_mtime))
@app.route('/<rid>',methods=['GET','POST'])
def review(rid):
    folder=root/rid
    if not re.fullmatch('[a-f0-9]{32}',rid) or not folder.is_dir():abort(404)
    job=jobs.status(folder)
    if job and job['state']!='done':
        if request.method=='POST':abort(409)
        partial=(folder/'history.db').is_file() and job['state']!='extracting'
        if partial and request.args.get('mode')=='review':
            return send_file(export(folder,'review'),as_attachment=True)
        return render_template('job.html',job=job,partial=partial)
    d=read(folder)
    for q in d['questions']:teaching.tag(q)
    if request.method=='POST':
        f=request.form
        if int(f['rev'])!=d['revision']:abort(409)
        if 'generate' in f:
            if answers.report(folder)['state']=='done':return redirect('/'+rid)
            return redirect('/'+rid+('' if answers.start(folder,d) else '?busy=1'))
        old=[Question.model_validate(q).model_dump() for q in d['questions']]
        old_by_id={q["id"]:q for q in old}
        qs=[Question.model_validate({**old_by_id.get(q.get("id"),{}),**q}).model_dump() for q in json.loads(f["questions"])]
        for q in qs:
            if not q['id']:q['id']=uid()
            teaching.tag(q)
        d.update(questions=qs,notes=f['notes'],revision=d['revision']+1)
        for r in d['sources']:r['reason']=f.get(r['id'],'')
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
        touched={page for q in qs if previous.get(q['id']) is None or
                 dict(previous[q['id']],approved=False)!=dict(q,approved=False)
                 for page in q['pages']}
        for p in d['pages']:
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
        save(folder,d);return redirect('/'+rid)
    if 'image' in request.args:
        i=request.args['image']
        if not re.fullmatch('[a-f0-9]+',i):abort(404)
        return send_file(folder/(i+'.png'))
    if 'mode' in request.args:return send_file(export(folder,request.args['mode']),as_attachment=True)
    return render_template('index.html',d=d,types=teaching.TYPES,ai=answers.report(folder),accepted={a['id']:a['answer'] for a in d.get('generated',[])},errors=issues(d),questions=json.dumps(d['questions'],ensure_ascii=False,indent=2))
