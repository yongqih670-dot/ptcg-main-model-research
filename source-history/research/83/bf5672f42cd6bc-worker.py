"""Single bounded fixture process; launched only by benchmarks/local_checks.py."""
import json
import os
from pathlib import Path
import sys
import time
import unittest

# The Windows venv redirector creates another process. Launch its exact base
# interpreter with -S, and load dependencies only from this project's venv.
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root.parents[4]/'.venv/Lib/site-packages'))
sys.path.insert(0,str(root/'tests'))
import psutil

if os.environ.get('CANDIDATE_LOCAL_WORKER') != 'synthetic-only-v1':
    raise SystemExit('Use the bounded local-check launcher')
out=Path(os.environ['CANDIDATE_FIXTURE_ROOT'])
if not out.resolve().is_relative_to(root):raise SystemExit('Fixture root escaped')
proc=psutil.Process();proc.cpu_affinity([int(os.environ['CANDIDATE_CPU_CORE'])])
if os.environ.get('CUDA_VISIBLE_DEVICES')!='':raise SystemExit('GPU must be hidden')
# Parent installs the Windows job limit before releasing this process.
started=time.monotonic()
while not (out/'GO').exists():
    if time.monotonic()-started>10:raise SystemExit('Guard handshake missing')
    time.sleep(.01)
import torch
torch.set_num_threads(1);torch.set_num_interop_threads(1)
assert torch.get_num_threads()==1 and torch.get_num_interop_threads()==1
temp=out/'scratch';temp.mkdir();os.environ['TMP']=os.environ['TEMP']=str(temp)
progress=out/'progress.json'
def publish(value):
    p=progress.with_suffix('.tmp');p.write_text(json.dumps(value),encoding='utf-8');deadline=time.monotonic()+1
    while True:
        try:os.replace(p,progress);return
        except PermissionError:
            if time.monotonic()>=deadline:raise
            time.sleep(.01)  # bounded Win32 reader/delete-sharing race
class Result(unittest.TextTestResult):
    def startTest(self,test):
        self.began=time.monotonic();publish({'test':test.id(),'monotonic_start':self.began})
        super().startTest(test)
    def stopTest(self,test):
        elapsed=time.monotonic()-self.began
        outcome='PASS'
        if any(t is test for t,_ in self.failures+self.errors):outcome='FAIL'
        if any(t is test for t,_ in self.skipped):outcome='SKIP'
        with (out/'results.jsonl').open('a',encoding='utf-8') as f:
            f.write(json.dumps({'test':test.id(),'status':outcome,'wall_seconds':elapsed,
                'rss_bytes':proc.memory_info().rss,'cpu_affinity':proc.cpu_affinity(),
                'torch_threads':torch.get_num_threads(),'GPU_visible':os.environ['CUDA_VISIBLE_DEVICES']})+'\n')
        super().stopTest(test)
suite=unittest.defaultTestLoader.discover(str(root/'tests'),pattern='test_*.py')
result=unittest.TextTestRunner(verbosity=2,resultclass=Result).run(suite)
modules={k:str(v.__file__) for k,v in list(sys.modules.items()) if k.startswith(('candidate.','baseline.')) and getattr(v,'__file__',None)}
assert all(Path(p).resolve().is_relative_to(root) for p in modules.values())
(out/'imports.json').write_text(json.dumps(modules,indent=2),encoding='utf-8')
raise SystemExit(0 if result.wasSuccessful() else 1)
