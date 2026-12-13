"""One direct-user pause request, bound to the already owned service identity."""
from pathlib import Path
import sys
R=Path(r'D:/project');p=R/'scripts/inspect_NT1_job.py';s=p.read_text(encoding='utf-8')
extra=r'''
assert props['ActiveState']=='active' and props['SubState']=='running'
from ptcg_lab.io import atomic_json,utcnow
target=j/'manual-training-control.json'
assert not target.is_symlink()
previous=json.loads(target.read_bytes()) if target.exists() else None
if previous:assert previous['run_id']==P['run'] and previous['lease_epoch']==P['lease']['lease_epoch']
request={'run_id':P['run'],'lease_epoch':P['lease']['lease_epoch'],'sequence':previous['sequence']+1 if previous else 0,
 'command':'stop','reason':'Direct sole-controller user instruction: pause current work; preserve complete model/Adam/allRNG/CPU sampler/pending/partial PPO; no next job.','at':utcnow()}
atomic_json(target,request)
result['cooperative_user_stop_request']=request
'''
needle="for name in ['progress.json',";assert needle in s;s=s.replace(needle,extra+'\n'+needle,1)
s=s.replace('print(x.stdout)', '''d=json.loads(x.stdout)
from ptcg_lab.io import atomic_json,utcnow,sha256
folder=R/'research/autonomy/activations/NT1-TR17B-tactical-20261109/user-pause-20261109';folder.mkdir(exist_ok=True)
target=folder/'COOPERATIVE_STOP_REQUEST.json';assert not target.exists()
atomic_json(target,{'at':utcnow(),'direct_user_text':'先暂停目前的工作','run_id':d['run_id'],'service':d['service'],'request':d['cooperative_user_stop_request'],'observed_progress':d.get('progress.json'),'observed_points':d.get('recovery_points'),'local_STOP_sha256':sha256(R/'research/autonomy/STOP')})
print(json.dumps({'service':d['service'],'request':d['cooperative_user_stop_request'],'progress':d.get('progress.json'),'points':d.get('recovery_points')}))
''')
sys.argv=[str(p),'20261109T112313Z_nt1-d0-science-001_7aea65']
exec(compile(s,str(p),'exec'),{'__file__':str(p),'__name__':'__main__'})
