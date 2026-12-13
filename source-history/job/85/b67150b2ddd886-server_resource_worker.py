"""Small fixed-payload resource probes; no GPU, model, or external data."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from .io import atomic_json,read_json,utcnow
from .server_workspace import owned_root,inside,admit


def wait(path,deadline):
    while not path.exists():
        if time.time()>deadline-10:raise TimeoutError('Audit barrier deadline')
        time.sleep(.02)


def run(ticket_path,child=False,quick=False):
    t=read_json(ticket_path);root=owned_root(t['project_root'],t['project_id']);job=inside(root,t['job_directory']);deadline=t['deadline_unix']
    if quick:
        with inside(root,job/'quick-child.bin').open('xb') as output:
            output.write(b'q'*2**20);output.flush();os.fsync(output.fileno())
        time.sleep(.1);return
    if child:
        atomic_json(job/'child-ready.json',{'pid':os.getpid(),'at':utcnow()});wait(job/'child-go.json',deadline)
        started=time.monotonic();path=inside(root,job/'normal.bin')
        with path.open('xb') as output:
            for _ in range(96):output.write(b'n'*(256*1024));output.flush();time.sleep(.035)
            os.fsync(output.fileno())
        atomic_json(job/'normal-done.json',{'at':utcnow(),'pid':os.getpid(),'bytes':24*2**20,'seconds':time.monotonic()-started})
        wait(job/'burst-go.json',deadline)
        with inside(root,job/'burst.bin').open('xb') as output:
            output.write(b'b'*(16*2**20));output.flush();os.fsync(output.fileno())
        while True:time.sleep(.05)
    wait(job/'guardian-ready.json',deadline)
    escape=False
    try:inside(root,root.parent/'forbidden-never-created')
    except ValueError:escape=True
    if not escape:raise RuntimeError('Directory escape was not refused')
    atomic_json(job/'payload-started.json',{'at':utcnow(),'pid':os.getpid(),'directory_escape_refused':escape,
                'root_uid':root.stat().st_uid,'canonical_root':str(root)})
    if t['audit_profile']=='disk_guard':
        tests={}
        for name,kwargs in [('workset',{'growth':11*2**30}),('free_reserve',{'growth':0,'free_reserve':shutil.disk_usage(root).free+1})]:
            try:admit(root,**kwargs)
            except OSError as exc:tests[name]={'refused':True,'error':str(exc)}
            else:raise RuntimeError('Disk negative admission unexpectedly passed')
        atomic_json(job/'disk-refusal.json',{'at':utcnow(),'tests':tests,'no_payload_allocation':True})
    elif t['audit_profile']=='io_stop':
        before=Path('/proc/self/io').read_text()
        quick_process=subprocess.Popen([sys.executable,'-B',str(job/'control/payload_worker.py'),'--ticket',str(ticket_path),'--quick'],cwd=job/'control')
        quick_process.wait(timeout=15)
        after=Path('/proc/self/io').read_text()
        atomic_json(job/'short-child-accounting.json',{'pid':quick_process.pid,'returncode':quick_process.returncode,
                    'bytes':2**20,'parent_io_before':before,'parent_io_after_wait':after})
        process=subprocess.Popen([sys.executable,'-B',str(job/'control/payload_worker.py'),'--ticket',str(ticket_path),'--child'],cwd=job/'control')
        wait(job/'child-ready.json',deadline);time.sleep(.2)
        atomic_json(job/'child-go.json',{'at':utcnow()});wait(job/'normal-done.json',deadline)
        # Let the guardian sample a stable child before the intentional burst.
        time.sleep(.3);atomic_json(job/'checkpoint-marker.json',{'at':utcnow(),'stage':'normal_io_complete_before_intentional_burst'})
        atomic_json(job/'burst-go.json',{'at':utcnow()})
    elif t['audit_profile'] not in ('heartbeat_loss','guardian_fault'):raise ValueError('Unregistered resource probe')
    while True:
        if time.time()>deadline-10:raise TimeoutError('Probe independently reached deadline')
        time.sleep(.05)


def main():
    p=argparse.ArgumentParser();p.add_argument('--ticket',required=True);p.add_argument('--child',action='store_true');p.add_argument('--quick',action='store_true')
    a=p.parse_args();run(a.ticket,a.child,a.quick)
