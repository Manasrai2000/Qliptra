from answers import generate
from unittest.mock import patch

lines=['a. 14 + 2 = b. 1 + 3 + 6 =','T O T O','1 4 1 1','+ 5 + 8','6 − 6 =',
       '3.14 + 1 =','Name a colour?','What is printed?', 'सूरज किस दिशा में उगता है?']
d=dict(document={'keys':[]},sources=[dict(id=str(i),raw=s,page=1) for i,s in enumerate(lines)],
       questions=[dict(answer_state='printed',source_ids=['7'])])
with patch('answers.ask',return_value='draft'):
    result=generate(d)
    assert [a['proposed'] for a in result['items']]==['16','10','19','19','0','draft',''],result
with patch('answers.ask',side_effect=TimeoutError):
    assert generate(d)['state']=='partial'
print('Answer checks passed')

import tempfile, json, zipfile
from pathlib import Path
import app, answers
with tempfile.TemporaryDirectory() as tmp:
    app.root=Path(tmp)
    doc=app.pdf.open()
    doc.new_page().insert_text((30,60),'1. 14 + 2 =')
    folder=app.ingest(doc.tobytes())
    data=app.read(folder)
    result=generate(data)
    (folder/'suggestions.json').write_text(json.dumps(result))
    client=app.app.test_client()
    url='/'+folder.name
    assert b'Approve answer' in client.get(url).data
    k=result['items'][0]['id']
    form=dict(rev=1,questions=json.dumps(data['questions']),notes='',answer_review='1')
    form['accept_'+k]='on'
    form['answer_'+k]='16'
    assert client.post(url,data=form).status_code==302
    assert app.read(folder)['questions'][0]['answer'] is None
    with zipfile.ZipFile(app.export(folder,'review')) as z:
        assert json.loads(z.read('chapter.json'))['generated'][0]['answer']=='16'
    print('Review integration passed')
from answers import evidence_answer
assert evidence_answer('गेंद का आकार कैसा है?', 'गेंद गोल है।')=='गोल'
assert evidence_answer('गेंद का आकार कैसा है?', 'गेंद गोल है। डिब्बा चौकोर है।')==''
