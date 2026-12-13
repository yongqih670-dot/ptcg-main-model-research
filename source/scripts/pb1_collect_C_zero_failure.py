"""Collect actual immutable zero-input engineering failure bytes, preserving all failures."""
from pathlib import Path
import base64
import hashlib
import json
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command


def main():
    began=time.monotonic();run=ROOT/'runs/20261110T054609Z_pb1-C-native-PPO-001_da6179'
    state_path=ROOT/'research/autonomy/state.json';state=read_json(state_path)
    if state.get('active_run_id') or state.get('active_job'):raise ValueError('Original C wrapper must be terminal')
    config=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
    support=run/'CPU-zero-failure-evidence-001';support.mkdir(exist_ok=False)
    remote=r'''import os,json,base64,hashlib,subprocess,signal
from pathlib import Path
signal.alarm(35)
lease=LEASE
job=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/lease['run_id']
assert job.resolve()==job and job.stat().st_uid==os.getuid()==1005
assert Path('/proc/sys/kernel/random/boot_id').read_text().strip()==lease['identity']['host_boot_id']
p=subprocess.run(['systemctl','--user','show',lease['unit'],'--property=InvocationID,ExecMainStartTimestampMonotonic,ActiveState,SubState,ControlGroup,Result,ExecMainStatus'],text=True,capture_output=True,check=True,timeout=10)
props=dict(line.split('=',1) for line in p.stdout.splitlines() if '=' in line)
assert props['InvocationID']==lease['identity']['invocation_id'] and props['ExecMainStartTimestampMonotonic']==lease['identity']['start_monotonic']
assert props['ActiveState']=='failed' and props['ControlGroup']=='' and props['ExecMainStatus']=='1'
files={}
for name in ['metrics.json','failure.json','framework-v2-cold-recovery.json','progress.json','payload-config.json','derived-inheritance.json','latest-exact-GPU-restore.json','complete-inherited-state-restore.json','recovery-v2.json','PB1-frozen-start-index.json','PB1-frozen-start.json','PB1-new-GPU-stream-origin.json','framework-v2-cadence.jsonl','phase-timing-train.json','training-updates.json','league.json','logs/payload.log']:
 path=job/name
 if not path.exists():continue
 assert not path.is_symlink() and path.stat().st_size<=4*2**20
 data=path.read_bytes();files[name]={'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'base64':base64.b64encode(data).decode()}
print(json.dumps({'identity':lease['identity'],'service':props,'files':files,'read_only':True}))
'''.replace('LEASE',repr(lease),1)
    result=subprocess.run(ssh_command(config),input=remote,text=True,capture_output=True,timeout=45)
    if result.returncode:
        atomic_json(support/'READ_FAILED.json',{'at':utcnow(),'CPU_seconds':time.monotonic()-began,'error':result.stderr[-1500:]})
        raise RuntimeError('Finite read failed; preserve this receipt')
    response=json.loads(result.stdout);fetched=support/'originals'
    for name,row in response['files'].items():
        data=base64.b64decode(row['base64'],validate=True)
        if len(data)!=row['bytes'] or hashlib.sha256(data).hexdigest()!=row['sha256']:raise ValueError('Original failure bytes changed')
        target=fetched/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
        if name!='metrics.json':
            existing=run/'remote-results'/name
            if existing.exists():
                if sha256(existing)!=row['sha256']:raise ValueError('Original terminal artifact conflicts with archived bytes')
            else:existing.parent.mkdir(parents=True,exist_ok=True);existing.write_bytes(data)
    actual=read_json(fetched/'metrics.json');progress=read_json(fetched/'progress.json')
    if (actual['complete'] or progress['model_state_revision'] or progress['pending_decisions'] or progress['next_series_id']
            or progress['control_stop_reason']!='Active execution allowance reached checkpoint reserve'):
        raise ValueError('This reconciliation is restricted to the actual zero-native/zero-optimizer startup case')
    old=run/'metrics.json'
    if old.exists():(support/'metrics.before.bin').write_bytes(old.read_bytes())
    metadata={'at':utcnow(),'source_run_id':run.name,'actual_original_training_metrics':
        {'path':(fetched/'metrics.json').relative_to(ROOT).as_posix(),'sha256':sha256(fetched/'metrics.json')},
        'actual_exact_terminal_service':response['service'],'zero_native_BO3':True,'zero_optimizer_steps':True,
        'original_failed_attempt_and_fees_retained':True,'acceptance_claimed':False}
    atomic_json(support/'ORIGINAL_FAILURE_BOUND.json',metadata)
    atomic_json(old,{**actual,'complete':False,'learning_role':'C','engineering_only':True,
        'actual_config':read_json(fetched/'payload-config.json'),'last_training_progress':progress,
        'controlled_outcome':'failed_before_first_native_sampling_due_to_completion_reserve',
        'original_zero_failure_evidence':{'path':(support/'ORIGINAL_FAILURE_BOUND.json').relative_to(ROOT).as_posix(),
                                        'sha256':sha256(support/'ORIGINAL_FAILURE_BOUND.json')},
        'final_service_identity':lease['identity'],'original_wrapper_exit1_retained':True})
    probes=[read_json(p) for p in run.glob('LIVE_OWNED_READONLY_*.json')]
    elapsed=time.monotonic()-began+2;cost=elapsed+sum(p['CPU_seconds'] for p in probes)
    fee=support/'CPU_ACCOUNTING.json';atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,
        'measured_fetch_and_sealing_plus2s':elapsed,'previous_actual_readonly_probes':sum(p['CPU_seconds'] for p in probes),
        'same_original_engineering_raw':run.name,'new_raw':0,'original_failed_attempt_preserved':True})
    phase=state['forward_phases']['PB1'];phase['CPU_seconds_charged']+=cost
    state['budget_used']['cpu_job_wall_hours']+=cost/3600
    phase['support_CPU_receipts'].append({'path':fee.relative_to(ROOT).as_posix(),'sha256':sha256(fee)})
    state.update(updated_at=utcnow(),last_completed_action='C engineering zero-input startup failure originals collected; no acceptance or science claimed')
    atomic_json(state_path,state)
    print({'zero_original_failure':metadata,'CPU_seconds':cost,'all_original_failures_preserved':True,
           'files_collected':list(response['files'])})


if __name__=='__main__':main()
