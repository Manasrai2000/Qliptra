"""Reproducible labelled engineering fixtures, not an unseen-book evaluation."""
import json,statistics,subprocess,sys,tempfile,time,resource
from pathlib import Path
import app

def fixture(mode,index):
    doc=app.pdf.open()
    page=doc.new_page(width=560,height=650)
    expected=[]
    for j in range(8):
        x,y=(24+275*(j//4),55+130*(j%4)) if mode=='columns' else (35,50+70*j)
        text=f'What is {index+3} plus {j+2}?'
        expected.append(text)
        string=f'{j+1}. {text}'
        if mode=='mixed' and j%2:
            with app.pdf.open() as src:
                p=src.new_page(width=420,height=48)
                p.insert_text((8,30),string,fontsize=17)
                page.insert_image((x,y-30,x+420,y+18),stream=p.get_pixmap(dpi=200).tobytes())
        else:page.insert_text((x,y),string,fontsize=17)
    return (page.get_pixmap(dpi=200).tobytes() if mode=='scan' else doc.tobytes()),expected


def run():
    report={}
    with tempfile.TemporaryDirectory() as tmp:
        app.root=Path(tmp)
        for mode,count in [('native',10),('scan',10),('mixed',5),('columns',5)]:
            times=[]
            correct=detected=0
            for i in range(count):
                data,expected=fixture(mode,i)
                start=time.perf_counter()
                result=app.read(app.ingest(data,columns=0))
                times.append(time.perf_counter()-start)
                if result['pages'][0]['error']:raise RuntimeError(result['pages'][0]['error'])
                detected+=len(result['questions'])
                for q in result['questions']:
                    if q['number'].isdigit() and 1<=int(q['number'])<=8:
                        correct+=int(q['prompt']==expected[int(q['number'])-1])
            report[mode]=dict(pages=count,expected=count*8,detected=detected,exact=correct,
                first=round(times[0],3),median=round(statistics.median(times),3),
                p95=round(statistics.quantiles(times,n=20,method='inclusive')[18],3))
    report['peak_MiB']={k:round(resource.getrusage(v).ru_maxrss/(1048576 if sys.platform=='darwin' else 1024),2)
        for k,v in [('python',resource.RUSAGE_SELF),('child',resource.RUSAGE_CHILDREN)]}
    print(json.dumps(report,indent=2))
if __name__=='__main__':run()
