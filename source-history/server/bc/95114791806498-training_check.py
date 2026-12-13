import argparse,time,os,json
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--ticket');a=p.parse_args();t=json.loads(Path(a.ticket).read_text());j=Path(t['job_directory'])
assert os.environ['CUDA_VISIBLE_DEVICES']=='' and t['cpu_quota_cores']==1 and t['memory_max_bytes']==256*2**20
(j/'CPU-fixture.json').write_text(json.dumps({'CUDA_VISIBLE_DEVICES':os.environ['CUDA_VISIBLE_DEVICES'],'CPU_cores':1,'memory_bytes':256*2**20,'new_scientific_decisions':0,'optimizer_steps':0,'pid':os.getpid()}))
while time.time()<t['deadline_unix']:time.sleep(.2)
