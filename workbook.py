"""Link reviewed editions and visual exercises to their original page renders."""
from pathlib import Path
import hashlib
import json
import os
import re

from PIL import Image


def legacy_hindi(page):
    return any(re.search('chanakya|devlys|kruti|walkman',font[3],re.I)
               for font in page.get_fonts())


def load_edition(d):
    digest=d['document']['sha256']
    path=Path(os.getenv('QLIPTRA_PROFILES','profiles'))/(digest+'.json')
    if not path.is_file() or d['document']['keys'] or d['document']['force']:
        return None
    edition=json.loads(path.read_text())
    if edition['sha256']!=digest:
        raise ValueError('Edition fingerprint mismatch')
    return edition


def attach(folder,d,q,page,bounds):
    key=hashlib.sha256(json.dumps([page,bounds]).encode()).hexdigest()[:24]
    if not any(a['id']==key for a in d['assets']):
        path=folder/(key+'.png')
        with Image.open(folder/f'{page}.png') as im:
            im.crop(bounds).save(path)
        d['assets'].append(dict(id=key,page=page,bounds_px=bounds,
            path='assets/'+path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    q['asset_ids'].append(key)


def reviewed_page(folder,d,edition,page,entry):
    n=entry['page']
    pix=page.get_pixmap(dpi=120)
    pix.save(str(folder/f'{n}.png'))
    entry['checked']=True
    entry['role']='reading'
    for row in edition['records']:
        if row['page']!=n:continue
        entry['role']='exercises'
        ident=row['id']
        labels='अबसद' if row['subject']=='H' else 'abcdefghij'
        choices=[dict(label=labels[i],text=v,asset_ids=[]) for i,v in enumerate(row.get('choices',[]))]
        q=dict(id=ident,section=edition['title'],number=row['number'],prompt=row['prompt'],
               options=choices,pages=[n],source_ids=[ident],answer=None,answer_state='absent',
               key_source=None,asset_ids=[],approved=row['status']!='review',
               solution=row['solution'],verification=row['status'],book_page=row['book_page'])
        bounds=[0,0,page.rect.width,page.rect.height]
        if row.get('crop'):
            box=[round(v*pix.width/420) for v in row['crop']]
            box[3]=min(box[3],pix.height)
            attach(folder,d,q,n,box)
            bounds=[round(v*page.rect.width/420,2) for v in row['crop']]
        d['sources'].append(dict(id=ident,page=n,role='question',method='reviewed transcription',
                                 raw=row['prompt'],bounds=bounds))
        d['questions'].append(q)


VISUAL=re.compile(r'\b(?:diagram|picture|illustration|image|graph|drawing|figure|pictured|grid|number line|count and write)\b|चित्र|आकृति|रेखाचित्र|शब्द.जाल',re.I)


def link_visuals(folder,d):
    sources={s['id']:s for s in d['sources']}
    for q in d['questions']:
        if not visual_prompt(q['prompt']):continue
        for n in q['pages']:
            page=next(p for p in d['pages'] if p['page']==n)
            if page['error']:continue
            refs=[sources[i]['bounds'] for i in q['source_ids'] if sources[i]['page']==n]
            if not refs:continue
            with Image.open(folder/f'{n}.png') as im:
                w,h=im.size
            scale=h/page['height']
            y0=max(0,int(min(b[1] for b in refs)*scale)-h//3)
            y1=min(h,int(max(b[3] for b in refs)*scale)+h//3)
            if y1>y0:attach(folder,d,q,n,[0,y0,w,y1])
        if q['asset_ids']:
            q['verification']='review'
            q['solution']=''


def normalize_hindi(text):
    # OCR can mistake है for the vocative हे at the end of a question.
    return re.sub(r'(ता|ती|सा|सी|या|रहा|रही) हे\s*\?',r'\1 है?',text)


def visual_prompt(text):
    return bool(VISUAL.search(text) or (
        re.search(r'how many|कितने|कितनी',text,re.I) and not re.search(r'\d',text)))
