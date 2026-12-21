from app import *
import tempfile,app as module,shutil
with tempfile.TemporaryDirectory() as tmp:
    module.root=Path(tmp)
    doc=pdf.open()
    doc.new_page().insert_text((56,80),'01. Pick one\n(A) First (B) Second\n2. Describe water',fontsize=18)
    doc.new_page().insert_text((56,80),'1. B',fontsize=18)
    f=ingest(doc.tobytes(),'1','2')
    d=read(f);q=d['questions']
    assert len(q)==2 and q[0]['answer']==['B'] and q[1]['answer']==None,q
    c=app.test_client();url='/'+f.name
    assert c.get(url).status_code==200 and c.get(url+'?mode=final').status_code==400
    export(f,'review')
    def post(v,crop=''):
        return c.post(url,data=dict(rev=v,questions=dump(q),page1='on',page2='on',crop=crop,notes=''))
    assert post(1,'1,1,1,300,300').status_code==302
    assert post(1).status_code==409
    q[0]['asset_ids']=[read(f)['assets'][0]['id']]
    q[1]['prompt']='=2+3 हिन्दी'+'x'*34000
    post(2)
    for item in q:item['approved']=True
    post(3)
    assert not issues(read(f)),issues(read(f))
    print(export(f,'final'))
    if shutil.which('tesseract'):
        scan=ingest(doc[0].get_pixmap(dpi=160).tobytes())
        assert read(scan)['sources'],read(scan)['pages']
        print('OCR',len(read(scan)['questions']))
        assert len(read(scan)["questions"])==2
