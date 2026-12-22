"""Synthetic fixtures only, no workbook files or profile lookup."""
import tempfile
from pathlib import Path
from unittest.mock import patch
import pymupdf
import layout
import vision


def test_visual():
    from PIL import Image,ImageDraw
    blank=Image.new('RGB',(200,160),'white')
    assert layout.vessel(blank) is None and layout.flames(blank)==[]
    draw=ImageDraw.Draw(blank)
    for x in range(50,151,25):draw.ellipse((x-4,10,x+4,24),fill='orange')
    assert len(layout.flames(blank))==5
    cells=[['मो','र'],['आ','म']]
    assert 'आम' in layout.search(cells,{'आम'})
    assert layout.search([['क','बू','त','र']],{'कबूतर','तोता'})=={'कबूतर':'कबूतर (1,1)→(1,4)'}
    assert layout.decode('yk')=='ला'
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        doc=pymupdf.open()
        page=doc.new_page()
        sprite=pymupdf.Pixmap(pymupdf.csRGB,pymupdf.IRect(0,0,20,20),False)
        sprite.clear_with(90)
        for i in range(3):
            page.insert_image((100+i*35,50,120+i*35,70),stream=sprite.tobytes())
        doc.save(folder/'original')
        q=dict(prompt='How many blocks?',visual=True,solution='',pages=[1],source_ids=['a'],answer_state='absent')
        d=dict(questions=[q],sources=[dict(id='a',words=[],bounds=[5,55,65,65])])
        layout.ground(folder,d)
        assert q['solution']=='3' and q['verification']=='review'
        q.update(prompt='How many legs?',solution='')
        layout.ground(folder,d)
        assert not q['solution']
    with patch('vision.infer',return_value={'positions':['left','right']}):
        assert vision.detail_answer(None,'How many stars?')[0]=='2'
    with patch('vision.infer',return_value={'positions':['1','2','3']}):
        assert vision.detail_answer(None,'How many stars?') is None
    with patch('vision.infer',return_value={'name':'3','shape':'round'}):
        assert not vision.detail_answer(None,'चित्र का नाम')
    print('Layout, Hindi and detail checks passed')


if __name__=='__main__':test_visual()
