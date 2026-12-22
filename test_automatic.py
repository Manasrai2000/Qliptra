import io
import json
from pathlib import Path
import tempfile
import time
from unittest.mock import patch
import zipfile

import app
import automatic
import jobs
import teaching
import vision


def run():
    assert teaching.classify('Match the pairs')=='Matching'
    assert teaching.classify('सही या गलत बताइए')=='True / false'
    assert teaching.classify('Circle the correct option','Choose', ['a','b'],True)=='MCQ'
    assert automatic.direct('8 12','Compare')=='<'
    assert automatic.direct('14 = tens + ones','Write tens and ones')=='1 ten, 4 ones'
    with tempfile.TemporaryDirectory() as tmp:
        app.root=Path(tmp)
        doc=app.pdf.open()
        page=doc.new_page()
        page.insert_text((30,60),'1. Identify the shape in the picture?')
        page.draw_circle((120,130),25)
        page.insert_text((30,200),'2. 9 + 8 =')
        pdf=doc.tobytes()
        def mock(image,instruction,schema,limit):
            assert image.exists() and len(vision.encode(image))>200
            assert "shape" in instruction
            return {'q1':{'answer':'1','evidence':'One outline'}}
        client=app.app.test_client()
        with patch('workbook.load_edition',side_effect=AssertionError),patch('vision.infer',side_effect=mock):
            response=client.post('/',data=dict(file=(io.BytesIO(pdf),'fresh.pdf'),pages='',keys='',columns='1',engine='automatic'))
            assert response.status_code==302
            folder=app.root/response.location.strip('/')
            for _ in range(100):
                if jobs.status(folder)['state']=='done':break
                time.sleep(.1)
            assert jobs.status(folder)['state']=='done',jobs.status(folder)
        d=app.read(folder)
        qs=d['questions']
        assert len(qs)==2 and qs[0]['solution']=='1' and qs[0]['asset_ids']
        assert qs[1]['solution']=='17' and qs[1]['method']=='rule'
        assert not any(q['approved'] for q in qs)
        assert folder.name not in client.get('/').text
        assert 'typeFilter' in client.get(response.location).text
        assert client.get(response.location+'?mode=final').status_code==400
        with zipfile.ZipFile(app.export(folder,'review')) as z:
            bank=json.loads(z.read('chapter.json'))
            assert len(bank['teacher_guide'])==2
            assert bank['teacher_guide'][0]['expected']=='1'
        qs[0]['solution']=''
        with patch('vision.infer',return_value={'q1':{'answer':'9','evidence':''}}):
            vision.solve(folder/'1.png',qs[:1])
        assert not qs[0]['solution']
        example=app.pdf.open()
        example.new_page().insert_text((25,50),'1. Pick a shape? (A) Ball (B) Square')
        d=app.ingest(example.tobytes(),automatic_mode=True)
        assert d['questions'][0]['question_type']=='MCQ'
        assert [o['label'] for o in d['questions'][0]['options']]==['A','B']
    print('Fresh upload, routing, image input, category, evidence and teacher guide tests passed')


if __name__=='__main__':
    run()
    q=[dict(prompt='How many birds?',number='i'),dict(prompt='How many hats?',number='ii')]
    with patch('vision.infer',return_value={'q1':3,'q2':-1}):
        vision.solve('page.png',q)
    assert q[0]['solution']=='3' and not q[1].get('solution')
    with patch('vision.infer',side_effect=[ValueError(),{'q2':dict(answer='2',evidence='Two hats visible')}]):
        vision.solve('page.png',q)
    assert q[1]['solution']=='2'
