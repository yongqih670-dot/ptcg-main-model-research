from pathlib import Path
import json,subprocess,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
rid='20261101T145839Z_tr15-native-v41-selfplay-difference-repair-001_8cd807';run=R/'runs'/rid
cfg=read_json(run/'config.json');epoch=read_json(run/'experiment.json')['remote_lease_epoch']
code='''import json,os,subprocess
from pathlib import Path
r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');j=r/'jobs'/RUN
assert j.resolve()==j and j.stat().st_uid==os.getuid()==1005
unit='ptcg-hybrid-trial-'+j.name.rsplit('_',1)[1]+'-'+str(EPOCH)+'.service'
out=subprocess.run(['systemctl','--user','show',unit,'--property=LoadState,ControlGroup,ActiveState,SubState,ExecMainStatus'],capture_output=True,text=True,timeout=10)
assert 'LoadState=not-found' in out.stdout and not (j/'ticket.json').exists() and not (j/'identity.json').exists()
print(json.dumps({'run_id':j.name,'unit':unit,'service_never_created':True,'ticket_absent':True,'identity_absent':True,
 'owned_partial_capsule_retained':True,'service':out.stdout,'bytes_retained':sum(p.stat().st_size for p in j.rglob('*') if p.is_file())}))
'''.replace('RUN',repr(rid)).replace('EPOCH',str(epoch))
result=subprocess.run(ssh_command(cfg),input=code,text=True,capture_output=True,timeout=45,check=True)
value=json.loads(result.stdout)
dest=R/'research/autonomy/activations/TR15-selfplay-100000-20261101/PARTIAL_INITIALIZE_RECONCILED.json'
atomic_json(dest,dict(value,at=utcnow()));print(json.dumps(value))
