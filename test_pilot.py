"""End-to-end regression cases using in-memory documents only."""
from pathlib import Path
from unittest.mock import patch
from tempfile import TemporaryDirectory
import io,json,time
import app,jobs,recognition,benchmark


def book(*texts):
    doc=app.pdf.open()
    for text in texts:
        page=doc.new_page()
        page.insert_text((40,60),text,fontsize=16)
    return doc.tobytes()


def wait(folder):
    history=[]
    for _ in range(700):
        state=jobs.status(folder)
        history.append(state)
        if state['state'] in ('failed','done'):break
        time.sleep(.03)
    assert history[-1]['state']=='done',history[-1]
    return history


def main():
    with TemporaryDirectory() as tmp:
        app.root=Path(tmp)
        client=app.app.test_client()
        data=book(*[f'{n}. Find the largest number?' for n in range(1,13)])
        res=client.post('/',data=dict(file=(io.BytesIO(data),'test.pdf'),engine='standard',pages='',keys='',columns='0'))
        assert res.status_code==302
        folder=app.root/res.location[1:]
        assert 'Waiting in queue' in client.get(res.location).text or jobs.status(folder)['state']!='queued'
        history=wait(folder)
        assert any(s.get('total')==12 and s['index']>0 for s in history)
        assert 'reviewMeter' in client.get(res.location).text
        before=app.read(folder)
        assert len(before['questions'])==12
        jobs.write(folder/'job.json',dict(state='extracting'))
        jobs.recover(app.root,app.save)
        wait(folder)
        assert app.read(folder)==before
        checkpoint=app.root/'partial'
        checkpoint.mkdir()
        (checkpoint/'original').write_bytes(data)
        import shutil
        shutil.copytree(folder/'checkpoints',checkpoint/'checkpoints')
        for p in folder.glob('*.png'):shutil.copy(p,checkpoint)
        (checkpoint/'2.png').write_bytes(b'incomplete')
        with patch('app.lines',wraps=recognition.lines) as scan:
            app.ingest(data,columns=0,folder=checkpoint)
            assert scan.call_count==1
        print('Standard progress, durable restart and selective page recovery passed')
        f=app.ingest(book('Passage 1\nThe sky is blue.\n01. Read the text\n(a) What colour is it?\n(b) What do you see?'))
        d=app.read(f)
        assert d['contexts'] and d['questions'][1]['parent_id']==d['questions'][0]['id']
        assert d['questions'][1]['context_id']==d['contexts'][0]['id']
        f=app.ingest(book('Unit 1\nItem 01: Pick one\n[A] Cold\n[B] Warm\nPage 1 of 1'),profile='worksheet-v1')
        d=app.read(f)
        assert d['questions'][0]['number']=='01' and len(d['questions'][0]['options'])==2,d['questions']
        f=app.ingest(book('0. What is','half of 0.5?'))
        d=app.read(f)
        assert d['questions'][0]['pages']==[1,2] and d['assets']
        f=app.ingest(book('1. Pick one\n(A) Apple (C) Cake','Answer Key\n1. B'))
        d=app.read(f)
        assert d['questions'][0]['answer_state']=='conflict'
        f=app.ingest(book('1. Why?','Answer Key\n1. Gravity'))
        assert app.read(f)['questions'][0]['answer']=='Gravity'
        f=app.ingest(book('Section 1\n1. Choose\n(A) Yes (B) No\nSection 2\n1. Choose\n(A) Yes (B) No','Answer Key\n1. B'))
        assert all(q['answer'] is None for q in app.read(f)['questions'])
        print('Passages, layout profile, continuation, crop and key checks passed')
        for mode in ['native','columns']:
            data,expected=benchmark.fixture(mode,1)
            d=app.read(app.ingest(data,columns=0))
            assert [q['prompt'] for q in d['questions']]==expected
        f=app.ingest(book('1. First?','2. Second?'))
        d=app.read(f)
        d['pages'][1]['error']='render'
        d['questions']=d['questions'][:1]
        d['questions'][0]['prompt']='Edited'
        app.retry_page(f,d,2)
        assert [q['prompt'] for q in d['questions']]==['Edited','Second?']
        print('Manual edit preserved across failed page retry')
        from PIL import Image
        import automatic
        visual=app.root/'picture'
        visual.mkdir()
        Image.new('RGB',(300,400),'white').save(visual/'1.png')
        example=dict(document={'keys':[]},pages=[dict(page=1,error='',height=400,width=300)],
                     sources=[dict(id=str(i),page=1,raw=t,words=[],bounds=[0,0,1,1]) for i,t in
                              enumerate(['3, इन चित्रों के नाम लिखिए और इनमें रंग भरिए-', 'a, /','(क) (ख)'])],
                     questions=[],assets=[])
        automatic.prepare(visual,example)
        assert len(example['questions'])==1 and 'चित्रों' in example['questions'][0]['prompt']
        print('Bare illustration labels preserved the picture task')
        from types import SimpleNamespace
        im=Image.new('RGB',(200,80),'white')
        args=(im,(0,0,50,50),1,1,False,{},'eng',SimpleNamespace(number=0),visual/'1.png','fixture')
        with patch('recognition.read_crop',return_value=[]) as read:
            recognition.cached_crop(*args)
            recognition.cached_crop(*args)
            assert read.call_count==1
            im.putpixel((5,5),(0,0,0))
            recognition.cached_crop(*args)
            assert read.call_count==2
        print('Matching OCR regions reused and changed pixels reprocessed')
if __name__=='__main__':main()
