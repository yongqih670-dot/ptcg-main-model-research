"""Immutable identity-bound proof of latest restore and first new official BO3."""
from pathlib import Path
import json,subprocess,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.archive_compressed import verify_archive
D=ROOT/'research/autonomy/activations/TR14-volume-100000-20261031';rid='20261031T111127Z_tr14-volume-segment-001_e112d1';run=ROOT/'runs'/rid
lease=read_json(run/'remote-job.json')
code='''import json,subprocess,hashlib,os
from pathlib import Path
lease=LEASE;root=Path('/srv/storage2/project_user/ptcg-hybrid-v3');job=root/'jobs'/lease['run_id']
assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
assert Path('/proc/sys/kernel/random/boot_id').read_text().strip()==lease['identity']['host_boot_id']
text=subprocess.run(['systemctl','--user','show',lease['unit'],'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState'],capture_output=True,text=True,check=True,timeout=10).stdout
identity=dict(x.split('=',1) for x in text.splitlines() if '=' in x)
assert identity['InvocationID']==lease['identity']['invocation_id'] and identity['ExecMainStartTimestampMonotonic']==lease['identity']['start_monotonic'] and identity['ActiveState']=='active'
def read(name):
 data=(job/name).read_bytes();return {'relative':name,'original_SHA256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'document':json.loads(data)}
proofs={n:read(n) for n in ['latest-exact-GPU-restore.json','complete-inherited-state-restore.json','progress.json','resource-training-control.json']}
rows=[read('series/%06d.json'%sid) for sid in range(1235,1238)]
for row in rows:assert row['document']['statuses']==['DONE','DONE'] and int(row['document']['policy_version'])==28
source=root/'jobs/20261030T142634Z_tr13-volume-segment-004_53eca8/recovery-v2.json';source_raw=source.read_bytes()
assert hashlib.sha256(source_raw).hexdigest()=='16afe37e0fe824f357b6ab7de5a3b4d2fc0c40b39c632e55df883e16c0bd7402'
assert len(json.loads(source_raw)['points'])==2
index=read('recovery-v2.json');assert index['document']['points']
assert not (job/'failure.json').exists()
print(json.dumps({'service_identity':identity,'identity':lease['identity'],'run_id':lease['run_id'],'lease_epoch':lease['lease_epoch'],
 'proofs':proofs,'new_complete_BO3':rows,'current_points':index,'accepted_source_two_recovery_points_retained':True,'training_process_active':True}))
'''.replace('LEASE',repr(lease))
result=subprocess.run(ssh_command(read_json(run/'config.json')),input=code,text=True,capture_output=True,timeout=35)
if result.returncode:raise RuntimeError(result.stderr)
live=json.loads(result.stdout);live['at']=utcnow()
restore=live['proofs']['latest-exact-GPU-restore.json']['document'];inherited=live['proofs']['complete-inherited-state-restore.json']['document']
assert restore['model_optimizer_all_RNG_exact'] and restore['actual_unique']==206957 and restore['version']==28
assert inherited['pending_decisions']==0 and inherited['next_series_id']==1235 and inherited['all_rng_and_CPU_sampler_exact']
archive=run/'online-archive';acks={read_json(p)['object']:read_json(p) for p in (archive/rid/'acks').glob('*.json')};verified=[]
for row in live['new_complete_BO3']:
 data=row['document'];ack=acks[data['trajectory_path']];assert ack['sha256']==data['trajectory_sha256'];verify_archive(archive,ack)
 verified.append({'series_id':data['series_id'],'learner_decisions':data['learner_decisions'],'trajectory_SHA256':ack['sha256'],
  'full_original_and_encoded_hashes_verified':True,'statuses':data['statuses']})
live['first_three_new_BO3_full_local_archive_verified']=verified
live.update(phase='TR14',scientific_parent_unique=206957,additional_target=100000,absolute_target=306957,
 local_capacity={'hard_GiB':200,'warning_GiB':160,'free_GiB_min':20},server_capacity_hard_GiB_unchanged=80,
 no_old_TR13_restart_no_unaccepted_v3_no_multiple_GPUs=True)
path=D/'ACTUAL_TRAINING_STARTED.json';assert not path.exists();atomic_json(path,live)
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
state=read_json(ROOT/'research/autonomy/state.json');assert state['active_run_id']==rid
continuation=read_json(ROOT/'research/autonomy/latest-continuation.json');continuation.update(at=utcnow(),current_phase='TR14_scientific_training',
 active_run_id=rid,TR14=state['forward_phases']['TR14'],budget_snapshot=state['budget_used'],TR14_actual_sampling_start=ref(path),
 next_action='Continue finite TR14 from complete v28 toward306957, then stop and frozen2450BO3 evaluation; original project and final reserves apply.')
atomic_json(ROOT/'research/autonomy/latest-continuation.json',continuation)
print({'training_started':True,'GPU':read_json(run/'remote-job.json')['actual_gpu_start_probe']['selected_row'][0],
 'new_full_BO3_verified':[x['series_id'] for x in verified],'progress':live['proofs']['progress.json']['document'],'evidence':ref(path)})
