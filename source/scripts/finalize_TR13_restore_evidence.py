"""Read-only live evidence: latest CUDA state, inherited tail and new official BO3."""
from pathlib import Path
import json,subprocess,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.archive_compressed import verify_archive
rid='20261030T142634Z_tr13-volume-segment-004_53eca8';run=ROOT/'runs'/rid
lease=read_json(run/'remote-job.json');dest=ROOT/'research/autonomy/activations/TR13-volume-100000-20261030/disconnect-recovery'
code='''import json,subprocess,hashlib,os
from pathlib import Path
lease=LEASE;root=Path('/srv/storage2/project_user/ptcg-hybrid-v3');job=root/'jobs'/lease['run_id']
assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
assert Path('/proc/sys/kernel/random/boot_id').read_text().strip()==lease['identity']['host_boot_id']
text=subprocess.run(['systemctl','--user','show',lease['unit'],'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState'],capture_output=True,text=True,check=True,timeout=10).stdout
identity=dict(x.split('=',1) for x in text.splitlines() if '=' in x)
assert identity['InvocationID']==lease['identity']['invocation_id'] and identity['ExecMainStartTimestampMonotonic']==lease['identity']['start_monotonic'] and identity['ActiveState']=='active'
def read(name):
 data=(job/name).read_bytes()
 return {'relative':name,'original_SHA256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'document':json.loads(data)}
proofs={n:read(n) for n in ['latest-exact-GPU-restore.json','complete-inherited-state-restore.json','progress.json','resource-training-control.json']}
rows=[read('series/%06d.json'%sid) for sid in range(924,927)]
for row in rows:assert row['document']['statuses']==['DONE','DONE'] and int(row['document']['policy_version'])==20
index=read('recovery-v2.json');assert len(index['document']['points'])==2
assert not (job/'failure.json').exists()
print(json.dumps({'service_identity':identity,'identity':lease['identity'],'run_id':lease['run_id'],'lease_epoch':lease['lease_epoch'],'proofs':proofs,'new_complete_BO3':rows,'current_two_points':index,'training_process_active':True}))
'''.replace('LEASE',repr(lease))
result=subprocess.run(ssh_command(read_json(run/'config.json')),input=code,text=True,capture_output=True,timeout=35)
if result.returncode:raise RuntimeError(result.stderr)
live=json.loads(result.stdout);live['at']=utcnow()
assert live['proofs']['latest-exact-GPU-restore.json']['document']['model_optimizer_all_RNG_exact']
assert live['proofs']['complete-inherited-state-restore.json']['document']['pending_decisions']==4146
archive=run/'online-archive';acks={read_json(p)['object']:read_json(p) for p in (archive/rid/'acks').glob('*.json')}
verified=[]
for row in live['new_complete_BO3']:
 d=row['document'];ack=acks[d['trajectory_path']]
 assert ack['sha256']==d['trajectory_sha256'];verify_archive(archive,ack)
 verified.append({'series_id':d['series_id'],'statuses':d['statuses'],'learner_decisions':d['learner_decisions'],'trajectory_SHA256':ack['sha256'],'full_original_and_encoded_hashes_verified':True})
live['first_three_new_BO3_full_local_archive_verified']=verified
path=dest/'ACTUAL_TRAINING_RESUMED.json';assert not path.exists();atomic_json(path,live)
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
combined=read_json(dest/'FULL_v20_CPU_AND_TAIL_ACCEPTED.json');combined.update(local_and_server_full_recovery_verified=True,
    server_fresh_GPU_recovery_pending=False,latest_GPU_and_complete_inherited_tail_proof=ref(path),optimizer_steps_executed_by_restore=0)
cp=dest/'FULL_v20_COMPLETE_RECOVERY_ACCEPTED.json';atomic_json(cp,combined)
report=read_json(dest/'RECOVERY_REPORT.json');report.update(at=utcnow(),new_scientific_GPU_restore_pending=False,
    complete_latest_recovery=ref(cp),actual_training_resumed=ref(path),actual_live_inspection=ref(path),
    first_new_full_BO3=[x['series_id'] for x in verified],last_committed_actual_unique=148296,
    current_training_progress=live['proofs']['progress.json']['document'],status='training_resumed_and_new_official_BO3_archived')
atomic_json(dest/'RECOVERY_REPORT.json',report)
s=read_json(ROOT/'research/autonomy/state.json');continuation=read_json(ROOT/'research/autonomy/latest-continuation.json')
assert s['active_run_id']==rid
continuation.update(at=utcnow(),current_phase='TR13_full_archive_and_training',active_run_id=rid,budget_snapshot=s['budget_used'],TR13=s['forward_phases']['TR13'],
    next_action='Continue exact v20/full-state/tail continuation toward absolute206935, then stop and execute original frozen2450BO3 endpoint evaluation; no full-suite reacceptance.',
    current_disconnect_recovery=ref(dest/'RECOVERY_REPORT.json'),latest_live_training_progress={'version':20,'actual_unique':148296,'stage_additional_unique':41361,
        'pending_at_live_observation':live['proofs']['progress.json']['document']['pending_decisions'],'proof':ref(path),'closed_raw_ledger_updates_at_segment_end':True},
    pending_CPU_support_aggregate=ref(dest/'PRESTART_SUPPORT_CPU_SEPARATE_LEDGER.json'))
atomic_json(ROOT/'research/autonomy/latest-continuation.json',continuation)
print({'actual_training_resumed':True,'new_complete_BO3_full_hash_verified':[x['series_id'] for x in verified],
    'latest_effective_unique':148296,'stage_new_effective_unique':41361,'progress':report['current_training_progress']})
