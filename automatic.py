"""Fresh document workflow. No lookup by filename, fingerprint or previous answers."""
from collections import defaultdict
import re
import tempfile
from pathlib import Path
from PIL import Image
import uuid

import answers
import teaching
import vision
import layout
import workbook

VISUAL=re.compile(r'picture|diagram|graph|chart|figure|map\b|grid|objects|count and write|number line|shown below|चित्र|आकृति|शब्द.जाल|रेखाचित्र|तालिका|नक्शा',re.I)
TASK=re.compile(r'^(?:write|find|name|fill|circle|read|mark|tick|cross|choose|draw|give|list|look|discuss|describe|complete|solve|match|arrange|add|subtract|use|explain|identify|observe|label|colour|tell|compare)\b|लिखिए|बताइए|चुनिए|कीजिए|लगाइए|बनाइए|भरिए|पहचानिए',re.I)
SUB=re.compile(r'^(?:\(([क-हa-z])\)|([a-i]|ii|iii|iv)[.)])\s*(.*)',re.I)
NUMBER=re.compile(r'^(?:Q\.?\s*)?(\d{1,3})[.,)]\s+(.+)',re.I)
NAMES='zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty'.split()


def clean(r):
    if r.get('parsed'):return r['parsed']
    native=' '.join(w[4] for w in r.get('words',[]) if w[5]=='native')
    return workbook.normalize_hindi(native or r['raw']).strip()


def direct(text,heading):
    nums=re.findall(r'\b\d{1,4}\b',text)
    if re.search(r'compare',heading,re.I) and len(nums)==2:
        a,b=map(int,nums)
        return '<' if a<b else '>' if a>b else '='
    if len(nums)==1:
        n=int(nums[0])
        if re.search('tens and ones',heading,re.I) and n<100:
            return f"{n//10} {'ten' if n//10==1 else 'tens'}, {n%10} {'one' if n%10==1 else 'ones'}"
        if re.search('write the number name',heading,re.I) and n<len(NAMES):
            return NAMES[n]
    if len(nums)>2 and re.search('arrange',heading,re.I):
        if ('descending' in heading.lower()) != ('ascending' in heading.lower()):
            return ', '.join(map(str,sorted(map(int,nums),reverse='descending' in heading.lower())))
    return ''


def prepare(folder,d):
    """Separate exercise rows, preserving authoritative printed answers and source IDs."""
    if d['document'].get('edition'):raise ValueError('Use fresh extraction for automatic processing.')
    parents={x.get('parent_id') for x in d['questions']}
    locked=[q for q in d['questions'] if q['answer_state']!='absent' or q.get('context_id') or q.get('parent_id') or
            q['id'] in parents or
            (len(q['pages'])==2 and q['pages'][1]==q['pages'][0]+1 and len(q['source_ids'])<=5 and q['prompt'].endswith('?'))]
    protected={s for q in locked for s in q['source_ids']}
    d['questions']=locked
    linked={i for q in locked for i in q['asset_ids']}
    d['assets']=[a for a in d['assets'] if a['id'] in linked]
    sums=defaultdict(list)
    for r,j,expr,value in answers.candidates(d):
        if value is not None:sums[r['id']].append((expr,value))
    grouped=defaultdict(list)
    for r in d['sources']:
        if r.get('role') not in ('excluded','heading','context') and r['id'] not in protected and r['page'] not in d['document']['keys']:
            grouped[r['page']].append(r)
    for page in d['pages']:
        n=page['page']
        if page['error'] or n in d['document']['keys']:continue
        lines=grouped[n]
        has_native=any(w[5]=='native' for r in lines for w in r.get('words',[]))
        lines=[r for r in lines if not has_native or any(w[5]=='native' for w in r['words'])
               or '?' in r['raw'] or TASK.search(r['raw'])]
        heading=''
        label=''
        current=None
        items=[]
        def emit(r,prompt,number='',value='',section='',visual=False):
            opts=[]
            choice=re.search(r'\(([^()]{1,35}/[^()]{1,35})\)',prompt)
            if choice:
                opts=[dict(label=chr(97+j),text=v.strip(),asset_ids=[]) for j,v in enumerate(choice[1].split('/'))]
            q=dict(id=uuid.uuid4().hex,number=number or str(len(items)+1),section=section,
                   prompt=prompt,options=opts,pages=[n],source_ids=[r['id']] if r else [],
                   answer=None,answer_state='absent',key_source=None,approved=False,asset_ids=[],
                   solution=value,verification='calculated' if value else 'pending',
                   method='rule' if value else 'unanswered',visual=bool(visual or VISUAL.search(prompt) or workbook.visual_prompt(prompt)))
            items.append(q)
            return q
        for i,r in enumerate(lines):
            line=clean(r)
            if not line or len(line)>520:continue
            if re.fullmatch(r'(?:[a-l][.]\s*)+(?:T O\s*)*',line,re.I) or re.fullmatch(r'(?:[a-l][.]\s*T O\s*)+',line,re.I):
                continue
            # Rows of bare picture labels belong to the illustration, not a new task.
            if re.fullmatch(r'(?:\([क-हa-z]\)\s*){2,}',line,re.I):continue
            if VISUAL.search(heading) and re.fullmatch(r'[a-z][.,]\s*[/|.,_-]*',line,re.I):continue
            opt=re.match(r'^(?:\(([A-D])\)|([A-D])[.)])\s*(.+)',line)
            if opt and items and (items[-1]['prompt'].endswith('?') or items[-1]['options'] or 'choose' in heading.lower()):
                items[-1]['options'].append(dict(label=opt[1] or opt[2],text=opt[3],asset_ids=[]))
                items[-1]['source_ids'].append(r['id'])
                continue
            if items and re.match(r'^\([अबसर]\)',line):
                if re.search('विकल्प|वैकल्पिक|प्रश्न',heading) or line.startswith('(अ)') or items[-1]['options']:
                    for letter,text in re.findall(r'\(([अबस])\)\s*([^()]+)',line):
                        if letter not in [o['label'] for o in items[-1]['options']]:
                            items[-1]['options'].append(dict(label=letter,text=text.strip(' _[]|'),asset_ids=[]))
                    items[-1]['source_ids'].append(r['id'])
                    continue
            marker=NUMBER.match(line)
            if marker:
                label,heading=marker.groups()
                # Inline choices in a numbered MCQ belong to the question, not new subparts.
                chunks=re.split(r'\s+(?:\(([A-D])\)|([A-D])[.)])\s*',heading)
                if len(chunks)>=7 and chunks[0].strip():
                    current=emit(r,chunks[0].strip(),label)
                    current['options']=[dict(label=chunks[k] or chunks[k+1],text=chunks[k+2].strip(),asset_ids=[])
                                        for k in range(1,len(chunks),3)]
                    continue
                current=None
                line=heading
            if sums[r['id']]:
                if current and current in items and current['prompt']==heading:items.remove(current)
                current=None
                for j,(expr,val) in enumerate(sums[r['id']]):
                    emit(r,expr,label+'.'+str(len(items)+1),val,heading)
                continue
            if re.match(r'^(?:Example|Solution|Answer)\s*[\d.:]',line,re.I):continue
            parts=re.split(r'\s+(?=[a-h]\.\s+)',line) if SUB.match(line) else [line]
            for piece in parts:
                sub=SUB.match(piece)
                if sub and not marker:
                    part=sub[1] or sub[2]
                    text=sub[3].strip()
                    if text in ('T O','a.','b.') or not text or re.fullmatch('[+–−=\\s-]*',text):continue
                    if current and current in items and current['prompt']==heading and not '?' in heading:
                        items.remove(current)
                        current=None
                    if not heading and not re.search(r'\?|___',text) and not TASK.search(text):continue
                    value=direct(text,heading)
                    emit(r,text,(label+' '+part).strip(),value,heading,visual=VISUAL.search(heading))
                elif '?' in piece or TASK.search(piece) or re.search(r'[A-Za-zऀ-ॿ].*_{3}',piece):
                    if re.search(r'^(?:answer|solution|example)\s*[:0-9]',piece,re.I):continue
                    if not marker and not sub and not '?' in piece and not '_' in piece and not VISUAL.search(piece) and not re.search('लिए|इए|ि[एये]|draw|write|discuss|describe|explain|choose|match|circle',piece,re.I):continue
                    if '?' in piece and i and piece[0].islower() and not marker:
                        prefix=[]
                        for prev in reversed(lines[max(0,i-2):i]):
                            if '?' in clean(prev) or '=' in clean(prev):break
                            prefix.insert(0,clean(prev))
                            if NUMBER.match(clean(prev)):break
                        piece=' '.join(prefix+[piece])
                    if len(piece)<5:continue
                    current=emit(r,piece,label if marker else '',direct(piece,heading))
                    if marker and not '?' in heading and len(heading)>10:current['section']=heading
                elif marker and VISUAL.search(piece):
                    current=emit(r,piece,label,visual=True)
        if not items and not any(n in q['pages'] for q in locked):
            # Scans with no OCR, and purely graphical tasks, still reach the vision model.
            if not lines or any(VISUAL.search(clean(r)) for r in lines):
                emit(None,'Identify any exercise in the illustration. Give its prompt and answer only if present.',visual=True)
        for q in items:
            teaching.tag(q)
            if q['visual'] and not q['solution']:
                with workbook.Image.open(folder/f'{n}.png') as im:
                    workbook.attach(folder,d,q,n,[0,0,*im.size])
                q['verification']='review'
            d['questions'].append(q)
    d['questions'].sort(key=lambda q:q['pages'][0])
    for q in d['questions']:teaching.tag(q)
    if (folder/'original').exists():layout.ground(folder,d)
    d['document'].update(method='fresh automatic',vision_model=vision.MODEL)
    return d


def batches(d):
    by_page=defaultdict(list)
    for q in d['questions']:
        if q['answer_state']=='absent' and not q.get('solution'):
            by_page[q['pages'][0]].append(q)
    for page in sorted(by_page,key=lambda n:(not any(q['visual'] for q in by_page[n]),n)):
        for start in range(0,len(by_page[page]),6):
            yield page,by_page[page][start:start+6]


def solve_batch(folder,d,page,group):
    details=[q for q in group if q.get('detail')]
    if details:
        meta=next(p for p in d['pages'] if p['page']==page)
        with Image.open(folder/f'{page}.png') as im,tempfile.TemporaryDirectory(dir=folder) as tmp:
            path=Path(tmp)/'object.png'
            for q in details:
                results=[]
                used_model=False
                for box in q['detail']:
                    coords=[round(v*scale) for v,scale in zip(box,[im.width/meta['width'],im.height/meta['height']]*2)]
                    crop=im.crop(coords)
                    if re.search('candles?|मोमबत्त',q['prompt'],re.I):
                        tips=layout.flames(crop)
                        if tips:
                            results.append((str(len(tips)),f'Flame centres at x = {tips}'))
                            continue
                    if re.search('चित्र.*नाम|नाम.*चित्र',q['prompt']):
                        label=layout.vessel(crop)
                        if label:
                            results.append(label)
                            continue
                    crop.thumbnail((640,640))
                    crop.resize((max(1,round(512*crop.width/max(crop.size))),max(1,round(512*crop.height/max(crop.size)))),Image.Resampling.LANCZOS).save(path)
                    used_model=True
                    try:result=vision.detail_answer(path,q['prompt'])
                    except (KeyError,TypeError,ValueError):result=None
                    if result:results.append(result)
                if len(results)==len(q['detail']):
                    q.update(solution=', '.join(a for a,e in results),evidence=' / '.join(e for a,e in results),
                             model=vision.MODEL if used_model else '',method='vision detail' if used_model else 'shape analysis',verification='review')
                elif vision.counting([q]):
                    q.update(verification='review',evidence='No reliable positions in the illustration. Count manually.')
        group=[q for q in group if not q['solution'] and not (q.get('detail') and vision.counting([q]))]
        if not group:return
    context=' '.join(clean(r) for r in d['sources'] if page-3<=r['page']<=page and '?' not in r['raw'])
    passages=[c['text'] for c in d.get('contexts',[]) if any(q.get('context_id')==c['id'] for q in group)]
    if passages:context=' '.join(passages)
    needs_image=any(q['visual'] or len(q['prompt'])<9 or q['question_type'] in
                    ('Matching','Sequencing','Diagram','Experiment') for q in group)
    image=folder/f'{page}.png'
    if needs_image and vision.counting(group) and len(group)>1:
        refs={s for q in group for s in q['source_ids']}
        boxes=[r['bounds'] for r in d['sources'] if r['id'] in refs]
        if boxes:
            height=next(p['height'] for p in d['pages'] if p['page']==page)
            with Image.open(image) as im, tempfile.TemporaryDirectory(dir=folder) as tmp:
                top=max(0,int(im.height*(min(b[1] for b in boxes)/height-.055)))
                bottom=min(im.height,int(im.height*(max(b[3] for b in boxes)/height+.055)))
                crop=Path(tmp)/'detail.png'
                im.crop((0,top,im.width,bottom)).save(crop)
                vision.solve(crop,group)
        else:vision.solve(image,group)
    else:
        vision.solve(image if needs_image else None,group,context[-500:])
    for q in group:
        if not q.get('solution'):
            q['verification']='review'
        elif q['question_type'] in ('Reflection','Creative','Experiment'):
            q['verification']='sample'
        elif q['visual']:
            q['verification']='review'


def run(folder,d,progress):
    jobs=list(batches(d))
    errors=[]
    for index,(page,group) in enumerate(jobs):
        progress(index,len(jobs),page,len(errors))
        try:
            solve_batch(folder,d,page,group)
        except (OSError,ValueError,KeyError,TypeError) as exc:
            errors.append(dict(page=page,reason=type(exc).__name__))
            for q in group:q['verification']='review'
            if isinstance(exc,ConnectionRefusedError) and len(errors)>=3:break
    d['document']['inference_errors']=errors
    d['document']['attempted_batches']=index+1 if jobs else 0
    d['document']['total_batches']=len(jobs)
    return d
