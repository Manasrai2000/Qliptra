"""Run as a single WSGI process. Renderer subprocesses must not launch recovery."""
from app import app,root,save
import jobs
from multiprocessing import current_process
if current_process().name=='MainProcess':
    jobs.recover(root,save)
