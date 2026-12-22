"""Serialise inference while allowing uploads to be extracted in the background."""
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
import json

import automatic

# PyMuPDF is not thread safe. Render in an isolated process,
# separate from any synchronous standard-mode PDF work in the web process.
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context

pool=ThreadPoolExecutor(max_workers=1)
slots=BoundedSemaphore(5)
active=set()


def extract(folder,settings):
    import app
    app.ingest((folder/'original').read_bytes(),**settings,folder=folder,automatic_mode=True)


def status(folder):
    path=folder/'job.json'
    if not path.exists():return None
    state=json.loads(path.read_text())
    if state['state'] in ('queued','extracting','answering') and folder.name not in active:
        state['state']='interrupted'
    if state['state']=='extracting' and (folder/'page-progress.json').exists():
        state.update(json.loads((folder/'page-progress.json').read_text()))
    return state


def submit(folder,save,settings,*,resume_answers=False):
    if not slots.acquire(False):return False
    active.add(folder.name)
    def update(state,**extra):
        tmp=folder/'job.tmp'
        tmp.write_text(json.dumps(dict(state=state,**extra)))
        tmp.replace(folder/'job.json')
    def worker():
        import app
        try:
            if not resume_answers:
                update('extracting')
                with ProcessPoolExecutor(max_workers=1,mp_context=get_context('spawn')) as renderer:
                    renderer.submit(extract,folder,settings).result()
            d=app.read(folder)
            def progress(index,total,page,errors):
                if index and index%4==0:
                    d['revision']+=1
                    save(folder,d)
                update('answering',index=index,total=total,page=page,errors=errors,
                       answered=sum(bool(q.get('solution') or q.get('answer')) for q in d['questions']),
                       candidates=len(d['questions']))
            automatic.run(folder,d,progress)
            d['revision']+=1
            save(folder,d)
            update('done',errors=len(d['document']['inference_errors']))
        except Exception as exc:
            update('failed',reason=type(exc).__name__)
        finally:
            active.discard(folder.name)
            slots.release()
    update('queued')
    pool.submit(worker)
    return True
