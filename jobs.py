"""Persistent job settings and isolated PDF rendering, one renderer at a time."""
from concurrent.futures import ThreadPoolExecutor,ProcessPoolExecutor
from multiprocessing import get_context
from threading import BoundedSemaphore,Lock
import json
import time
import automatic

pool=ThreadPoolExecutor(max_workers=1)
standard=ThreadPoolExecutor(max_workers=1)
renderer_lock=Lock()
guard=Lock()
slots=BoundedSemaphore(5)
active=set()
pending={'queued','extracting','answering'}


def write(path,value):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value))
    tmp.replace(path)


def extract(folder,settings,auto):
    import app
    app.ingest((folder/'original').read_bytes(),**settings,folder=folder,automatic_mode=auto)


def status(folder):
    path=folder/'job.json'
    if not path.exists():return None
    state=json.loads(path.read_text())
    if state['state'] in pending and folder.name not in active:
        state['state']='interrupted'
    if state['state']=='extracting' and (folder/'page-progress.json').exists():
        state.update(json.loads((folder/'page-progress.json').read_text()))
    return state


def submit(folder,save,settings,*,resume_answers=False,auto=True):
    with guard:
        if folder.name in active or not slots.acquire(False):return False
        active.add(folder.name)
    def update(state,**extra):
        write(folder/'job.json',dict(state=state,engine='automatic' if auto else 'standard',**extra))
    def worker():
        import app
        try:
            if not resume_answers:
                with renderer_lock:
                    update('extracting')
                    with ProcessPoolExecutor(max_workers=1,mp_context=get_context('spawn')) as renderer:
                        renderer.submit(extract,folder,settings,auto).result()
            if not auto:
                update('done')
                return
            d=app.read(folder)
            def progress(index,total,page,errors):
                if index:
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
            update('failed',reason=str(exc)[:160] if isinstance(exc,ValueError) else type(exc).__name__)
        finally:
            with guard:
                active.discard(folder.name)
                slots.release()
    try:
        write(folder/'settings.json',dict(settings=settings,auto=auto,created=time.time()))
        update('queued')
        (pool if auto else standard).submit(worker)
    except Exception:
        with guard:
            active.discard(folder.name)
            slots.release()
        raise
    return True


def resume(folder,save):
    import app
    cfg=json.loads((folder/'settings.json').read_text())
    if folder.name in active:return False
    db=folder/'history.db'
    existing=False
    if db.exists():
        with app.db(folder) as con:
            existing=bool(con.execute('select 1 from revisions limit 1').fetchone())
    return submit(folder,save,cfg['settings'],auto=cfg['auto'],resume_answers=existing)


def recover(root,save):
    for path in sorted(root.glob('*/settings.json'),key=lambda p:p.stat().st_mtime):
        folder=path.parent
        state=status(folder)
        if not state or state['state']=='interrupted':
            resume(folder,save)
