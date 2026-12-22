"""Ground visual tasks in PDF geometry. All coordinates refer to this upload."""
from collections import defaultdict
import re
import pymupdf as pdf

# Common consonants and dependent vowels in legacy Hindi typefaces.
BASE=dict(zip('d x p t V M r Fk n /k u i Q c Hk e ; j y o l g [k "k \'k'.split(),
              'कगचजटडतथदधनपफबभमयरलवसहखषश'))
VOWEL={'':'','k':'ा','h':'ी','q':'ु','w':'ू','s':'े','S':'ै','ks':'ो','kS':'ौ'}
LEXICONS=[
 ('चिड़|चिडि|पक्ष','कौआ कबूतर गौरैया कोयल बाज बगुला हंस उल्लू चील शुतुरमुर्ग तोता मैना मोर बतख मुर्गा तीतर बुलबुल चकोर सारस कठफोड़वा गिद्ध बटेर कबूतरी कौवा पपीहा'),
 ('फल','आम सेब नाशपाती केला पपीता संतरा अमरूद बेर अनार तरबूज अंगूर जामुन लीची अनानास'),
 ('जानवर|पशु','बाघ शेर हाथी घोड़ा गाय गधा बैल लोमड़ी हिरण खरगोश भालू बंदर बकरी कुत्ता बिल्ली ऊँट')]


def decode(token):
    if re.fullmatch('[ऀ-ॿ]{1,5}',token):return token
    for base in (token[:2],token[:1]):
        suffix=token[len(base):]
        if base in BASE and suffix in VOWEL:return BASE[base]+VOWEL[suffix]
    return ''


def search(rows,words):
    found={}
    for y,row in enumerate(rows):
        for x in range(len(row)):
            for dx,dy in [(1,0),(0,1),(1,1),(-1,1),(-1,0),(0,-1),(1,-1),(-1,-1)]:
                i,j=x,y
                value=''
                while 0<=j<len(rows) and 0<=i<len(rows[j]) and rows[j][i]:
                    value+=rows[j][i]
                    if value in words and (i,j)!=(x,y):
                        found.setdefault(value,f'{value} ({y+1},{x+1})→({j+1},{i+1})')
                    if len(value)>24:break
                    i+=dx
                    j+=dy
    return found


def grid(page,prompt):
    vocabulary=next((v for pattern,v in LEXICONS if re.search(pattern,prompt)),None)
    if not vocabulary:return
    lines=defaultdict(list)
    for x,y,r,b,t,*_ in page.get_text('words'):
        lines[round(y)].append(((x+r)/2,decode(t)))
    rows=[]
    for y,line in sorted(lines.items()):
        line.sort()
        if not 3<=len(line)<=32 or sum(bool(t) for _,t in line)<len(line)*.65:continue
        gap=(line[-1][0]-line[0][0])/(len(line)-1)
        if gap<8 or any(abs(x-line[0][0]-i*gap)>gap*.22 for i,(x,_) in enumerate(line)):continue
        if rows and (len(rows[-1][1])!=len(line) or y-rows[-1][0]>gap*1.8 or
                     abs(line[0][0]-rows[-1][1][0][0])>gap*.25):continue
        rows.append((y,line))
    if len(rows)<3:return
    found=search([[t for _,t in row] for _,row in rows],set(vocabulary.split()))
    for n,word in enumerate('एक दो तीन चार पाँच छह सात आठ नौ दस'.split(),1):
        if word in prompt.split() and len(found)!=n:return
    if found:return ', '.join(found),'पंक्ति, स्तंभ — '+' / '.join(found.values())


def ground(folder,d):
    with pdf.open(folder/'original') as doc:
        bypage=defaultdict(list)
        for q in d['questions']:
            if q['visual'] and q['answer_state']=='absent' and not q['solution']:bypage[q['pages'][0]].append(q)
        sources={s['id']:s for s in d['sources']}
        for number,questions in bypage.items():
            page=doc[number-1]
            if page.rotation:continue
            pictures=[]
            for item in page.get_image_info(hashes=True):
                box=pdf.Rect(item['bbox'])
                if page.rect.contains(box) and 10<box.width<page.rect.width*.6 and 10<box.height<page.rect.height*.5:
                    pictures.append((box,item['digest']))
            for q in questions:
                prompt=q['prompt']
                if re.search('शब्द.जाल|शब्दजाल',prompt):
                    result=grid(page,prompt)
                    if result:q.update(solution=result[0],evidence=result[1],method='grid lookup',verification='review')
                if not q['source_ids']:continue
                line=sources[q['source_ids'][0]]
                y=(line['bounds'][1]+line['bounds'][3])/2
                if re.match('how many|कितने|कितनी',prompt,re.I) and not re.search(r'\d|more than|fewer|altogether|difference|left over',prompt,re.I):
                    right=max((w[2] for w in line['words'] if w[5]=='native'),default=0)
                    matches=[(b,h) for b,h in pictures if b.x0>=right-3 and abs((b.y0+b.y1)/2-y)<min(18,b.height*.55)]
                    # Ignore repeated empty fields at the right margin.
                    matches=[(b,h) for b,h in matches if not any((k==h or (b.x0>page.rect.width*.75 and abs(a.width-b.width)<1 and abs(a.height-b.height)<1)) and abs(a.x0-b.x0)<2 and abs(a.y0-b.y0)>b.height for a,k in pictures)]
                    if len(matches)>1 and len(set(h for _,h in matches))==1 and not re.search(r'\b(?:legs|ears|eyes|parts|wheels|colours|colors)\b|पैर|आँख|कान|पहिए|रंग|more|fewer|altogether|\d',prompt,re.I):
                        boxes=sorted((b for b,_ in matches),key=lambda b:b.x0)
                        if all(a.x1<=b.x0+1 for a,b in zip(boxes,boxes[1:])):
                            q.update(solution=str(len(matches)),method='repeated image',verification='review',
                                evidence='Separate copies at PDF x = '+', '.join(str(round(b.x0)) for b in boxes))
                    elif len(matches)==1:
                        q['detail']=[list(matches[0][0])]
                elif re.search('चित्र.*नाम|नाम.*चित्र',prompt):
                    boxes=[b for b,_ in pictures if y<b.y0<y+page.rect.height*.15 and b.height>page.rect.height*.08]
                    if 1<=len(boxes)<=6:q['detail']=[list(b) for b in sorted(boxes,key=lambda b:b.x0)]


def flames(image):
    """Count evenly spaced, separate yellow tips in the upper portion of a cake."""
    from PIL import ImageOps
    im=ImageOps.contain(image.convert('RGB'),(320,320))
    w,h=im.size
    if min(w,h)<50:return []
    pixels=im.load()
    cols=[]
    for x in range(w):
        hits=0
        for y in range(int(h*.235)):
            r,g,b=pixels[x,y]
            if r>180 and g>125 and r-b>65:hits+=1
        if hits>=max(2,h*.025):cols.append(x)
    groups=[]
    for x in cols:
        if not groups or x-groups[-1][-1]>max(2,w*.012):groups.append([])
        groups[-1].append(x)
    centers=[round(sum(g)/len(g)) for g in groups if len(g)>=w*.018]
    if len(centers)<2 or len(centers)>20:return []
    gaps=[b-a for a,b in zip(centers,centers[1:])]
    if max(gaps)>1.6*min(gaps) or abs((centers[0]+centers[-1])/w-1)>.35:return []
    return centers


def vessel(image):
    """Suggest Hindi labels for simple outline drawings with a neck and rounded body."""
    gray=image.convert('L').resize((100,100))
    if sum(gray.histogram()[235:])<5500 or sum(gray.histogram()[:180])<120:return
    mask=gray.point(lambda x:255 if x<180 else 0)
    bounds=mask.getbbox()
    if not bounds:return
    l,t,r,b=bounds
    ratio=(r-l)*image.width/((b-t)*image.height)
    mask=mask.crop(bounds).resize((100,100))
    bands=[mask.crop((0,y,100,y+5)).getbbox() for y in range(0,100,5)]
    if not all(bands):return
    widths=[v[2]-v[0] for v in bands]
    if min(widths[11:15])<86 or widths[-1]>78:return
    if .85<ratio<1.2 and 48<widths[1]<76 and min(widths[2:4])<widths[1] and widths[6]>78 and widths[15]>72:
        return 'मटका','चौड़ा मुँह, छोटी गर्दन और गोल पेट'
    if .32<ratio<.66 and widths[0]<35 and max(widths[2:5])<62 and widths[8]<84 and widths[16]>75:
        return 'सुराही','ऊपर ढक्कन, लंबी पतली गर्दन और नीचे चौड़ा पेट'
