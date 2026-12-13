
import argparse,os,time
from pathlib import Path
from ptcg_lab.io import read_json,atomic_json
from ptcg_lab.active_clock import ServiceClock,WaitRecorder,process_ticks
p=argparse.ArgumentParser();p.add_argument('--ticket');a=p.parse_args();t=read_json(a.ticket);j=Path(t['job_directory'])
assert os.environ['CUDA_VISIBLE_DEVICES']==''
c=ServiceClock(j,t['run_id'],t['lease_epoch'],t['active_clock_scope'],reserve=1)
c.register(os.getpid(),process_ticks(os.getpid()));c.start()
time.sleep(2)
w=WaitRecorder(j,t['run_id'],t['lease_epoch']);began=last=time.monotonic()
while time.monotonic()-began<8:
 time.sleep(.1);now=time.monotonic();w.add(now-last);last=now
w.add(0,force=True)
atomic_json(j/'wait-completed.json',{'wait_seconds':w.total,'no_more_wait_credit_after_this_point':True})
# Deliberately remain alive: systemd must expire after the finite earned wait.
time.sleep(60)
raise RuntimeError('Finite active timeout was not enforced')
