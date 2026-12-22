"""Independent source coverage, risky notation and reference validation."""
import re
from collections import defaultdict
from PIL import Image
import workbook

FORMULA=re.compile(r'[⁰-⁹₀-₉²³¹√÷−∑]|\d\s*[/⁄]\s*\d|\d+\.\d+|\b\d+\s*(?:kg|cm|km|ml|mg|mm|m/s)\b|\btable\b|तालिका',re.I)
START=re.compile(r'^(?:(?:Q(?:uestion)?|प्रश्न)\s*\.?\s*)?([०-९0-9]+)[.)](?!\d)|^\(([क-ह]|[a-z]|[ivx]+)\)',re.I)


def annotate(folder,d):
    src={r['id']:r for r in d['sources']}
    used=defaultdict(list)
    pages={p['page']:p for p in d['pages']}
    for q in d['questions']:
        for sid in q['source_ids']:used[sid].append(q)
        if q.get('key_source'):used[q['key_source']].append(q)
        q['language']='hi' if re.search('[ऀ-ॿ]',q['prompt']) else 'en'
        if d['document'].get('edition'):continue
        for sid in q['source_ids']:
            r=src[sid]
            if not FORMULA.search(r['raw']):continue
            n=r['page']
            meta=pages[n]
            with Image.open(folder/f'{n}.png') as im:w,h=im.size
            left,top,right,bottom=r['bounds']
            sy=h/meta['height']
            pad=h//4 if re.search(r'table|तालिका',r['raw'],re.I) else 28
            box=[0,max(0,int(top*sy)-pad),w,min(h,int(bottom*sy)+pad)]
            workbook.attach(folder,d,q,n,box)
            q['asset_ids']=list(dict.fromkeys(q['asset_ids']))
            q.update(verification='review',approved=False,visual=True)
    for r in src.values():
        if r['role'] in ('heading','context','key','excluded'):continue
        if used[r['id']]:r['role']='question'
        else:r['role']='unresolved'
        if START.search(r['raw']) or re.search(r'\([A-D]\).*\([A-D]\)',r['raw']):
            r['marker']=True
    refresh(d)


def refresh(d):
    pages=[p['page'] for p in d['pages']]
    src={r['id']:r for r in d['sources']}
    for asset in d['assets']:
        asset['owners']=[q['id'] for q in d['questions'] if asset['id'] in q['asset_ids'] or
                         any(asset['id'] in o['asset_ids'] for o in q['options'])]
        asset.setdefault('caption','')
    d['coverage']=[dict(page=n,markers=sum(bool(r.get('marker')) for r in src.values() if r['page']==n),
        candidates=sum(n in q['pages'] for q in d['questions']),
        unassigned=[r['id'] for r in src.values() if r['page']==n and r['role']=='unresolved' and not r.get('reason')])
        for n in pages]


def checks(d,flag):
    ids={q['id'] for q in d['questions']}
    contexts={c['id'] for c in d.get('contexts',[])}
    for group in ('sources','assets','contexts'):
        if len({r['id'] for r in d.get(group,[])})!=len(d.get(group,[])):flag(group,'Duplicate ID')
    for q in d['questions']:
        if q.get('context_id') and q['context_id'] not in contexts:flag(q['id'],'Missing passage')
        if q.get('parent_id') and (q['parent_id'] not in ids or q['parent_id']==q['id']):flag(q['id'],'Missing or invalid parent')
        if q.get('options') and isinstance(q['answer'],list) and len(q['answer'])>1 and not q.get('multiple'):
            flag(q['id'],'Single choice requires one printed label')
    for ctx in d.get('contexts',[]):
        if not any(q.get('context_id')==ctx['id'] for q in d['questions']):flag(ctx['id'],'Passage has no question')
