import json
import os
import tempfile
from pathlib import Path

import app
import workbook


def run():
    d=dict(document={'keys':[]},sources=[
        dict(raw='(क) हवा कैसी हे?',page=1,id='a'),
        dict(raw='(ख) जल कहाँ जाता हे?',page=1,id='b')],questions=[])
    app.parse(d)
    assert [q['prompt'] for q in d['questions']]==['हवा कैसी है?','जल कहाँ जाता है?']
    assert workbook.visual_prompt('Count and write.')
    assert workbook.visual_prompt('चित्र देखकर बताओ।')
    assert not workbook.visual_prompt('How many are left after 4 of 7 leave?')
    with tempfile.TemporaryDirectory() as tmp:
        app.root=Path(tmp)
        os.environ['QLIPTRA_PROFILES']=tmp
        doc=app.pdf.open()
        page=doc.new_page()
        page.insert_text((30,60),'1. Look at the picture. How many circles?')
        page.draw_circle((100,100),10)
        data=doc.tobytes()
        folder=app.ingest(data)
        raw=app.read(folder)
        assert raw['questions'][0]['verification']=='review' and raw['assets']
        digest=app.sha(data)
        entry=dict(id='A1',subject='E',page=1,book_page=1,number='1',prompt='How many circles?',
                   status='checked',solution='1',crop=[0,0,200,160])
        (app.root/(digest+'.json')).write_text(json.dumps(dict(sha256=digest,title='Test',records=[entry])))
        reviewed=app.ingest(data)
        d=app.read(reviewed)
        assert not app.issues(d) and d['questions'][0]['solution']=='1'
        app.export(reviewed,'final')
        assert reviewed.name not in app.app.test_client().get('/').text
        doc.new_page()
        assert 'edition' not in app.read(app.ingest(doc.tobytes()))['document']
    print('Hindi, visual links, edition matching and export passed')


if __name__=='__main__':
    run()
