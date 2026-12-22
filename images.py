"""Match raster or vector regions to labelled options and nearby source rows."""
from collections import defaultdict
import pymupdf as pdf
import re
import workbook


def link(folder,d):
    if d['document'].get('edition'):return
    bypage=defaultdict(list)
    sources={s['id']:s for s in d['sources']}
    for q in d['questions']:
        for n in q['pages']:bypage[n].append(q)
    with pdf.open(folder/'original') as doc:
        if not doc.is_pdf:return
        for meta in d['pages']:
            n=meta['page']
            if meta['error'] or n not in bypage:continue
            page=doc[n-1]
            regions=[pdf.Rect(i['bbox']) for i in page.get_image_info()]
            if hasattr(page,'cluster_drawings'):
                try:regions.extend(page.cluster_drawings())
                except (ValueError,RuntimeError):pass
            width,height=meta['width'],meta['height']
            with workbook.Image.open(folder/f'{n}.png') as im:sx,sy=im.width/width,im.height/height
            lines=[s for s in sources.values() if s['page']==n]
            owners=[]
            for q in bypage[n]:
                for sid in q['source_ids']:
                    if sources[sid]['page']==n:owners.append((q,sources[sid]))
            for raw in regions[:300]:
                box=raw*page.rotation_matrix & page.rect
                if box.width<16 or box.height<14 or box.get_area()>.62*width*height:continue
                candidates=[]
                for q,row in owners:
                    left,top,right,bottom=row['bounds']
                    if meta.get('gutter') and (box.x0<meta['gutter'])!=(left<meta['gutter']):continue
                    dist=max(0,box.y0-bottom,top-box.y1)
                    if dist>height*.14:continue
                    if re.search(r'\b(?:figure|fig\.?|diagram|picture|graph|chart|table)\b|चित्र|तालिका',q['prompt'],re.I) or q['options']:
                        candidates.append((dist,q,row))
                if not candidates:continue
                candidates.sort(key=lambda c:c[0])
                dist,q,row=candidates[0]
                choices=[]
                for _,candidate,r in candidates:
                    for opt in candidate['options']:
                        if opt['text'].strip():continue
                        for word in r.get('words',[]):
                            if word[4].strip('().')==opt['label'] and word[2]<=box.x0+3 and box.x0-word[2]<50 and box.y0-8<word[1]<box.y1+8:
                                choices.append((candidate,opt))
                captions=[r for r in lines if 0<=r['bounds'][1]-box.y1<20 and
                          box.x0-10<r['bounds'][0]<box.x1 and re.match(r'Fig|Table|चित्र|तालिका',r['raw'],re.I)]
                if captions:box.include_rect(pdf.Rect(captions[0]['bounds']))
                bounds=[max(0,int(box.x0*sx)-5),max(0,int(box.y0*sy)-5),
                        min(im.width,int(box.x1*sx)+5),min(im.height,int(box.y1*sy)+5)]
                close=list(dict.fromkeys(c['id'] for delta,c,_ in candidates if delta<=dist+6))
                if len(choices)==1:
                    q,opt=choices[0]
                    dest=opt
                elif len(close)>1 or len(choices)>1:
                    meta.setdefault('figure_candidates',[]).append(dict(bounds=bounds,questions=close))
                    continue
                elif not q.get('visual') and not workbook.visual_prompt(q['prompt']):continue
                else:dest=q
                workbook.attach(folder,d,dest,n,bounds)
                dest['asset_ids']=list(dict.fromkeys(dest['asset_ids']))
                if captions:
                    asset=next(a for a in d['assets'] if a['id']==dest['asset_ids'][-1])
                    asset['caption']=captions[0]['raw']
                q.update(verification='review',approved=False,visual=True)
