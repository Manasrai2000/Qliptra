"""Explicit local layout presets. Never infer a publisher from the file name."""
from pathlib import Path
import os,json,re,hashlib

def catalog():
    directory=Path(os.getenv('QLIPTRA_LAYOUTS','layouts'))
    return sorted(p.stem for p in directory.glob('*.json') if re.fullmatch('[a-zA-Z0-9_-]{1,60}',p.stem))

def get(name):
    if not name:return {}
    if name not in catalog():raise ValueError('Choose a known layout profile')
    raw=(Path(os.getenv('QLIPTRA_LAYOUTS','layouts'))/(name+'.json')).read_bytes()
    config=json.loads(raw)
    if not isinstance(config.get('version'),int) or config.get('columns',0) not in (0,1,2):
        raise ValueError('Invalid layout profile')
    for key in ['heading','ignore','question','option']:
        if config.get(key):re.compile(config[key])
    return dict(config,name=name,sha256=hashlib.sha256(raw).hexdigest())

def apply(config,rows):
    for r in rows:
        for key in ('ignore','heading','question','option'):
            if config.get(key):
                match=re.match(config[key],r['raw'],re.I)
                if match:
                    if key=='ignore':r.update(role='excluded',reason='Layout profile '+config['name'])
                    elif key=='heading':r.update(role='heading')
                    else:
                        r['parsed']=('Q. '+match['label']+'. ' if key=='question' else '('+match['label']+') ')+r['raw'][match.end():]
                    break
