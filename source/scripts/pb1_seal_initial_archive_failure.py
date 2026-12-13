"""Read-only evidence sealing for the original zero-update case139 failure."""
from pathlib import Path
import base64
import io
import json
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.archive_ack import validate_ack
from ptcg_lab.framework_v2_training import semantic_digest
import torch


def main():
    began=time.monotonic()
    run=ROOT/'runs/20261109T211721Z_pb1-joint-supervised-003_b2214c'
    target=run/'INITIAL_ARCHIVE_FAILURE_SEALED.json'
    if target.exists():raise FileExistsError('Immutable failure evidence')
    state=read_json(ROOT/'research/autonomy/state.json')
    if state.get('active_job') or state.get('active_run_id'):raise ValueError('Sole controller must be idle')
    lease=read_json(run/'remote-job.json')
    validate_no_unreconciled_remote(ROOT,{'remote_job':lease})
    expected=lease['identity']
    remote=r'''import json,subprocess,base64,os
from pathlib import Path
expected=EXPECTED
root=Path('/srv/storage2/project_user/ptcg-hybrid-v3')
job=root/'jobs'/'20261109T211721Z_pb1-joint-supervised-003_b2214c'
assert job.resolve()==job and job.stat().st_uid==os.getuid()==1005
assert Path('/proc/sys/kernel/random/boot_id').read_text().strip()==expected['host_boot_id']
p=subprocess.run(['systemctl','--user','show',expected['unit'],'--property=InvocationID,ExecMainStartTimestampMonotonic,MainPID,ControlGroup,ActiveState,SubState,Result,ExecMainStatus'],check=True,text=True,capture_output=True,timeout=15)
props=dict(line.split('=',1) for line in p.stdout.splitlines() if '=' in line)
assert props['InvocationID']==expected['invocation_id'] and props['ExecMainStartTimestampMonotonic']==expected['start_monotonic']
group=props['ControlGroup']; path=Path('/sys/fs/cgroup'+group)/'cgroup.procs'
pids=path.read_text().split() if group and path.exists() else []
assert props['MainPID']=='0' and not pids and props['ActiveState']=='failed'
names=['recovery-v2.json','framework-v2-cadence.jsonl','latest-exact-GPU-restore.json','training-updates.json','league.json']
files={}
for name in names:
 path=job/name
 assert path.is_file() and not path.is_symlink() and path.stat().st_size<=2**20
 files[name]=base64.b64encode(path.read_bytes()).decode()
config=json.loads((job/'payload-config.json').read_text())
print(json.dumps({'service_properties':props,'cgroup_PIDs':pids,'files':files,'failed_prefix':config['archive_restore'],'read_only_no_server_write':True}))
'''.replace('EXPECTED',repr(expected),1)
    config=read_json(run/'config.json')
    response=subprocess.run(ssh_command(config),input=remote,text=True,capture_output=True,timeout=45)
    if response.returncode:raise RuntimeError('Read-only exact owned service verification failed: '+response.stderr[-1500:])
    observed=json.loads(response.stdout)
    for name,encoded in observed.pop('files').items():
        path=run/'remote-results'/name
        raw=base64.b64decode(encoded,validate=True)
        if path.exists():
            if path.read_bytes()!=raw:raise ValueError('Never replace another immutable result')
        else:path.write_bytes(raw)
    index=read_json(run/'remote-results/recovery-v2.json')
    if (index['run_id'],index['epoch'])!=(run.name,139) or len(index['points'])!=1:raise ValueError('Expected only the first failed zero-update point')
    point=index['points'][0]
    if point['generation'] or point['model']['state_revision'] or any(point['cursor'].values()):raise ValueError('Unexpected positive state')
    archive=run/'online-archive'
    acks=[read_json(p) for p in (archive/run.name/'acks').glob('*.json')]
    verified={}
    for ack in acks:
        validate_ack(ack,run.name,139,ack['object'],ack['sha256'],ack['bytes'],ack['sequence'])
        verified[ack['object']]=verify_archive(archive,ack,collect=True)
    model=torch.load(io.BytesIO(verified[point['model']['object']['path']]),map_location='cpu',weights_only=False)
    tail=torch.load(io.BytesIO(verified[point['tail']['path']]),map_location='cpu',weights_only=False)
    value={**model,**tail}
    value.pop('v2_reference_map')
    expected_digest=value.pop('state_semantic_sha256')
    if semantic_digest(value)!=expected_digest:raise ValueError('Full zero-state semantic hash differs')
    origin_ref=config['PB1_fork_input']
    origin=torch.load(ROOT/origin_ref['path'],map_location='cpu',weights_only=False)
    if sha256(ROOT/origin_ref['path'])!=origin_ref['sha256']:raise ValueError('Original fork changed')
    for key in ('model','optimizer'):
        if semantic_digest(value[key])!=semantic_digest(origin[key]):raise ValueError('A positive step unexpectedly occurred')
    if value['supervised_state']['positive_optimizer_steps'] or value['supervised_state']['logs']:raise ValueError('Unexpected supervised update')
    if read_json(run/'remote-results/training-updates.json')!=[]:raise ValueError('Unexpected PPO update')
    restore=read_json(run/'remote-results/latest-exact-GPU-restore.json')
    if not restore['complete'] or not restore['model_optimizer_all_RNG_exact'] or restore['optimizer_steps_executed']:raise ValueError('Initial exact GPU restore evidence differs')
    elapsed=time.monotonic()-began
    # Include a conservative upper bound for the preceding local diagnosis,
    # tests and code preparation that had no individual controlled timer.
    cpu=elapsed+60
    receipt={'at':utcnow(),'complete':True,'source_run_id':run.name,'original_failure_and_attempt_preserved':True,
        'cause':'prepare passed mutable archive-prefix.json instead of its existing immutable checkpoint prefix copy',
        'observed':observed,'actual_zero_revision':0,'original_model_and_fresh_Adam_exact':True,
        'exact_GPU_all_RNG_restore_observed':True,'positive_supervised_steps':0,'scientific_PPO_credit':0,
        'full_original_hash_ACK_objects_verified':len(acks),'two_points_or_cold_acceptance_claimed':False,
        'read_only_probe_and_archive_audit_seconds':elapsed,'prior_local_support_conservative_upper_bound_seconds':60,
        'CPU_seconds':cpu,'new_engineering_or_research_raw':False,'script_sha256':sha256(__file__)}
    atomic_json(target,receipt)
    state['budget_used']['cpu_job_wall_hours']+=cpu/3600
    phase=state['forward_phases']['PB1']
    for kind,key in [('CPU','cpu'),('GPU','gpu')]:
        phase[kind+'_seconds_charged']=(state['budget_used'][key+'_job_wall_hours']-phase['baseline_budget_used'][key+'_job_wall_hours'])*3600
    ref={'path':target.relative_to(ROOT).as_posix(),'sha256':sha256(target),'CPU_seconds':cpu}
    phase.setdefault('support_CPU_receipts',[]).append(ref)
    phase['latest_failure_reconciliation']=ref
    phase['actual_CUDA_zero_origin_restored']=True
    phase.pop('actual_CUDA_execution_seconds_observed',None)
    state.update(updated_at=utcnow(),last_completed_action='PB1 case139 failed zero-state hash and owned terminal sealed')
    atomic_json(ROOT/'research/autonomy/state.json',state)
    continuation=read_json(ROOT/'research/autonomy/latest-continuation.json')
    continuation.update(at=utcnow(),budget_snapshot=state['budget_used'],active_run_id=None,
        next_action='Prepare immutable-prefix-repaired joint case within remaining original engineering raw; all science held; raw9 proposal requires revision after the latest failure')
    continuation['PB1']=phase
    atomic_json(ROOT/'research/autonomy/latest-continuation.json',continuation)
    print({k:receipt[k] for k in ('complete','positive_supervised_steps','full_original_hash_ACK_objects_verified','CPU_seconds')})


if __name__=='__main__':main()
