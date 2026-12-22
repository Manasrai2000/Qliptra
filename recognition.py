"""Read native text and image regions in display coordinates."""
import csv,io,math,os,re,statistics,subprocess,unicodedata,uuid,hashlib,json
from PIL import Image
import pymupdf as pdf
import workbook

VERSION='reader-5'


from functools import lru_cache
@lru_cache(maxsize=1)
def engine_version():
    try:
        result=subprocess.run(['tesseract','--version'],capture_output=True,timeout=5,check=True)
        return result.stdout.decode(errors='replace').splitlines()[0]
    except (OSError,IndexError,subprocess.SubprocessError):
        return 'unavailable'


def tsv(im,lang,dpi):
    buf=io.BytesIO()
    im.save(buf,format='PNG',dpi=(dpi,dpi))
    result=subprocess.run(['tesseract','stdin','stdout','-l',lang,'--dpi',str(dpi),'--psm','6','-c','tessedit_create_tsv=1'],
        env={**os.environ,'OMP_THREAD_LIMIT':'1'},input=buf.getvalue(),capture_output=True,timeout=120,check=True)
    out=[]
    for w in csv.DictReader(io.StringIO(result.stdout.decode()),delimiter='\t',quoting=csv.QUOTE_NONE):
        if not w['text'].strip():continue
        x,y,a,b=[int(w[k]) for k in ('left','top','width','height')]
        out.append([x,y,x+a,y+b,w['text'],'ocr',float(w['conf'])])
    return out


def skew(im):
    thumb=im.convert('L')
    thumb.thumbnail((700,700))
    def score(angle):
        rotated=thumb.rotate(angle,fillcolor=255)
        line=rotated.resize((1,rotated.height),Image.Resampling.BOX).tobytes()
        return sum((a-b)**2 for a,b in zip(line,line[1:]))
    return max([0]+[i/2 for i in range(-10,11)],key=score)


def read_crop(im,rect,sx,sy,legacy,entry,lang,page):
    x0,y0,x1,y1=rect
    crop=im.crop(rect).convert('L')
    if crop.getextrema()[0]>224:return []
    first='hin' if legacy else lang
    trials=[]
    def attempt(image,language,dpi,angle=0):
        words=tsv(image,language,dpi)
        confidence=statistics.mean(w[6] for w in words) if words else 0
        trials.append((confidence,words,language,dpi,angle,image.size))
    attempt(crop,first,240)
    raw=' '.join(w[4] for w in trials[0][1])
    mixed=bool(re.search('[ऀ-ॿ]',raw) and re.search('[A-Za-z]',raw))
    if mixed or trials[0][0]<72:
        attempt(crop,'eng+hin' if first=='hin+eng' else 'hin+eng',240)
    if max(t[0] for t in trials)<72:
        angle=skew(crop)
        if page.parent.is_pdf and not page.rotation:
            clip=pdf.Rect(x0*sx,y0*sy,x1*sx,y1*sy)
            pix=page.get_pixmap(clip=clip,dpi=300,colorspace=pdf.csGRAY)
            high=Image.frombytes('L',(pix.width,pix.height),pix.samples)
        else:
            high=crop.resize((round(crop.width*1.25),round(crop.height*1.25)),Image.Resampling.LANCZOS)
        attempt(high.rotate(angle,resample=Image.Resampling.BICUBIC,fillcolor=255),first,300,angle)
        if max(t[0] for t in trials)<65 and min(high.size)>250:
            attempt(high.rotate(angle+180,resample=Image.Resampling.BICUBIC,fillcolor=255),first,300,angle+180)
    def score(t):
        chars=''.join(token[4] for token in t[1])
        # Isolated Latin OCR noise on legacy Hindi pages can inflate confidence.
        penalty=25*len(re.findall('[A-Za-z]',chars))/max(1,len(chars)) if legacy else 0
        return t[0]-penalty
    confidence,words,language,dpi,angle,(w,h)=max(trials,key=score)
    strings=[' '.join(v[4] for v in t[1]) for t in trials]
    info=dict(bounds=[x0*sx,y0*sy,x1*sx,y1*sy],dpi=dpi,language=language,angle=angle,
              confidence=round(confidence,2),readings=strings,scale=[crop.width*sx/w,crop.height*sy/h])
    entry.setdefault('ocr',[]).append(info)
    if abs(angle)>90:entry.setdefault('warnings',[]).append('Possible upside-down scan. Check reading order.')
    if len({unicodedata.normalize('NFC',re.sub(r'\s','',text)) for text in strings})>1 or confidence<60:
        entry.setdefault('warnings',[]).append('Compare OCR readings with the source, including digits, signs and vowel marks.')
    sine,cosine=math.sin(math.radians(angle)),math.cos(math.radians(angle))
    def inverse(x,y):
        u,v=x-w/2,y-h/2
        return ((x0+max(0,min(w,w/2+u*cosine-v*sine))*crop.width/w)*sx,
                (y0+max(0,min(h,h/2+u*sine+v*cosine))*crop.height/h)*sy)
    for word in words:
        pts=[inverse(x,y) for x in word[:3:2] for y in word[1:4:2]]
        word[:4]=[op(p[i] for p in pts) for op in (min,max) for i in (0,1)]
    return words


def gutter(rows,width):
    # Require aligned text on both sides and a mostly clear central gap.
    if len(rows)<4:return None
    height=statistics.median(r[3]-r[1] for r in rows)
    choices=[]
    for i in range(34,67):
        cut=width*i/100
        left=[r for r in rows if r[2]<cut-width*.02]
        right=[r for r in rows if r[0]>cut+width*.02]
        if min(len(left),len(right))<2 or len(rows)-len(left)-len(right)>len(rows)*.08:continue
        paired={round(r[1]/max(height,1)) for r in right if any(abs(l[1]-r[1])<height for l in left)}
        if len(paired)<2:continue
        gap=min(r[0] for r in right)-max(l[2] for l in left)
        if gap>width*.05:choices.append((len(paired),-abs(i-50),cut))
    return max(choices)[2] if choices else None


def cached_crop(im,rect,sx,sy,legacy,entry,lang,page,path,namespace):
    """Resume within an interrupted page without importing another run's OCR."""
    if not namespace:return read_crop(im,rect,sx,sy,legacy,entry,lang,page)
    cache=path.parent/'checkpoints'/'regions'
    cache.mkdir(parents=True,exist_ok=True)
    identity=json.dumps([namespace,VERSION,page.number,rect,sx,sy,legacy,lang])
    digest=hashlib.sha256(identity.encode())
    digest.update(im.crop(rect).tobytes())
    file=cache/(digest.hexdigest()+'.json')
    try:
        result=json.loads(file.read_text())
        payload=result['data']
        if hashlib.sha256(json.dumps(payload).encode()).hexdigest()!=result['checksum']:
            raise ValueError('Incomplete region')
        words=payload['words']
        details=payload['details']
    except (OSError,ValueError,TypeError,KeyError):
        details={}
        words=read_crop(im,rect,sx,sy,legacy,details,lang,page)
        payload=dict(words=words,details=details)
        tmp=file.with_suffix('.tmp')
        tmp.write_text(json.dumps(dict(data=payload,checksum=hashlib.sha256(json.dumps(payload).encode()).hexdigest())))
        tmp.replace(file)
    for k,v in details.items():entry.setdefault(k,[]).extend(v)
    return words


def lines(page,path,columns,force,entry=None,lang='eng+hin',namespace=None):
    if entry is None:entry={}
    is_pdf=page.parent.is_pdf
    pix=page.get_pixmap(dpi=240 if is_pdf else round(page.get_image_info()[0]['width']*72/page.rect.width))
    pix.save(str(path))
    legacy=workbook.legacy_hindi(page)
    sx,sy=page.rect.width/pix.width,page.rect.height/pix.height
    entry.update(rotation=page.rotation,pixels=[pix.width,pix.height],units='points' if is_pdf else 'pixels',
                 pixel_to_page=[sx,sy],derotation=list(page.derotation_matrix))
    rows=[]
    areas=[]
    if not (legacy or force):
        for word in page.get_text('words'):
            box=pdf.Rect(word[:4])*page.rotation_matrix
            if '�' in word[4]:areas.append(box+(-8,-4,8,4))
            elif word[4].strip():rows.append([*box,word[4],'native',None])
    if not rows:areas=[page.rect]
    else:
        for item in page.get_image_info():
            box=pdf.Rect(item['bbox'])*page.rotation_matrix & page.rect
            if box.width>=40 and box.height>=15:areas.append(box)
    if areas:
        with Image.open(path) as im:
            native=list(rows)
            seen=[]
            for box in sorted(areas,key=lambda b:-b.get_area()):
                box=box & page.rect
                if box.is_empty or any(a.contains(box) for a in seen):continue
                seen.append(box)
                rect=(int(box.x0/sx),int(box.y0/sy),min(im.width,math.ceil(box.x1/sx)),min(im.height,math.ceil(box.y1/sy)))
                if rect[2]<=rect[0] or rect[3]<=rect[1]:continue
                for word in cached_crop(im,rect,sx,sy,legacy,entry,lang,page,path,namespace):
                    x,y=(word[0]+word[2])/2,(word[1]+word[3])/2
                    if not any(r[0]<=x<=r[2] and r[1]<=y<=r[3] for r in native):rows.append(word)
    if not is_pdf:
        for row in rows:
            row[:4]=[v/k for v,k in zip(row[:4],[sx,sy]*2)]
        for region in entry.get('ocr',[]):
            region['bounds']=[v/k for v,k in zip(region['bounds'],[sx,sy]*2)]
            region['scale']=[v/k for v,k in zip(region['scale'],[sx,sy])]
        entry.update(width=pix.width,height=pix.height,pixel_to_page=[1,1])
    if entry.get('ocr') and abs(entry['ocr'][0]['angle'])>90 and len(entry['ocr'])==1:
        entry['inverted']=True
    width=page.rect.width if is_pdf else pix.width
    split=gutter(rows,width) if columns==0 else width/2 if columns==2 else None
    entry.update(columns=2 if split else 1,gutter=split)
    if not rows:entry.setdefault('warnings',[]).append('No readable text. Check the page image before marking it complete.')
    out=[]
    for col in (reversed(range(entry['columns'])) if entry.get('inverted') else range(entry['columns'])):
        groups=[]
        for r in sorted(rows,key=lambda r:r[1]+r[3],reverse=bool(entry.get('inverted'))):
            if split:
                if r[0]<split<r[2]:
                    if col:continue
                elif int((r[0]+r[2])/2>=split)!=col:continue
            if not groups or abs(sum(r[1:4:2])-sum(groups[-1][0][1:4:2]))>max(5,r[3]-r[1]):groups.append([])
            groups[-1].append(r)
        for g in groups:
            g.sort(reverse=bool(entry.get('inverted')))
            raw=' '.join(r[4] for r in g)
            out.append(dict(id=uuid.uuid4().hex,raw=raw,search=unicodedata.normalize('NFC',' '.join(raw.split())),
                method='+'.join(sorted({r[5] for r in g})),column=col+1,words=g,
                bounds=[f(r[i] for r in g) for i,f in enumerate([min,min,max,max])],role='unresolved'))
    return out
