"""Finish the current AC1 job, then run the independently frozen evaluation."""
from pathlib import Path
import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import time

import psutil
from ac1_prepare import AUTONOMY, BASE, CONTROLLER, ROOT, ref
from ac1_register import GIB, observe
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.pb2_scope import validate_shared, validate_stage
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

STATE = AUTONOMY/'state.json'
LOCK = AUTONOMY/'job.lock'
POLICY = AUTONOMY/'policy.json'


def run_script(path, *arguments):
    return subprocess.run([sys.executable, '-X', 'utf8', '-B', path, *arguments], cwd=ROOT,
                          check=True).returncode


def wait_original(run, maximum=86400):
    state = read_json(STATE)
    assert state['controller_thread_id']==CONTROLLER
    assert run.name in state['forward_phases']['AC1']['training_run_ids']
    if state['active_run_id'] == run.name:
        owner = read_json(LOCK)
        try:
            process = psutil.Process(owner['pid'])
            if process.create_time()!=owner['created'] or 'scripts/run_experiment.py' not in process.cmdline():
                raise ValueError('The original local training controller identity changed')
            process.wait(timeout=maximum)
        except psutil.NoSuchProcess:
            pass
    state = read_json(STATE)
    if state['active_run_id'] or state['active_job'] or LOCK.exists():
        raise ValueError('The original job still needs its exact terminal reconciliation')
    validate_no_unreconciled_remote(ROOT,state)
    assert state['last_run_id']==run.name
    attempts = read_json(run/'attempts.json')
    assert len(attempts)==1 and attempts[0]['status'] in ('completed','checkpointed')


def prepare_next(run):
    began=time.monotonic()
    state=read_json(STATE)
    phase=state['forward_phases']['AC1']
    arm=phase['arms']['D']
    if arm['latest_scientific_source']!=run.name or arm['training_finished']:
        raise ValueError('Only an unfinished, sealed, latest AC1 state can continue')
    config=read_json(run/'config.json')
    proof=read_json(ROOT/arm['latest_full_archive_audit']['path'])
    catalog_path=(ROOT/arm['latest_full_archive_audit']['path']).with_name('verified-archive-catalog.json')
    catalog=read_json(catalog_path)
    assert catalog['all_full_raw_and_encoded_SHA256_verified'] and proof['new_unique']>=0
    lease=read_json(run/'remote-job.json')
    observed=observe(config)
    if observed['owned_running_services']:
        raise ValueError('The owned server still has an active job')
    growth=config['reserved_future_bytes']
    used=sum(observed['owned_workspace_bytes_by_root'])+256*2**20
    ceiling=math.ceil((used+1.3*growth+GIB)/GIB)*GIB
    assert observed['server_free_bytes']-(ceiling-used)>=20*GIB
    ordinal=len(phase['training_run_ids'])+1
    capacity_path=BASE/f'SERVER_CAPACITY_{ordinal:03d}.json'
    assert not capacity_path.exists()
    atomic_json(capacity_path,{**observed,'forecast_growth_bytes':growth,'prospective_hard_max_bytes':ceiling})
    config.update(source_run_id=run.name,TR17_lineage_parent_run_id=run.name,
                  existing_restore_source={'run_id':run.name,'lease_epoch':lease['lease_epoch'],
                      'identity':lease['identity'],'manifest_sha256':sha256(run/'remote-training-manifest.json')},
                  source_v2=arm['latest_source_v2'],PB2_latest_scientific_state_seal=arm['latest_state_seal'],
                  local_archive_sources=catalog['objects'],
                  AC1_capacity={'observed_bytes':used,'physical_free_bytes':observed['server_free_bytes'],
                                'hard_max_bytes':ceiling,'receipt_sha256':sha256(capacity_path)})
    phase.update(capacity=config['AC1_capacity'],capacity_receipt=ref(capacity_path))
    used_budget=state['budget_used']
    before=read_json(POLICY)
    policy=read_json(POLICY)
    budget=policy['budget']
    seconds=read_json(run/'attempts.json')[0]['counted_execution_seconds']
    remaining=config['target_decisions']-proof['actual_unique']
    hours=max(8,math.ceil(1.3*remaining*seconds/max(1,proof['new_unique'])/3600)) if proof['new_unique'] else 8
    further_raw=max(1,math.ceil(hours/8))
    phase['raw_limits']['training']=max(phase['raw_limits']['training'],len(phase['training_run_ids'])+further_raw)
    stage_gpu=used_budget['gpu_job_wall_hours']-phase['baseline_budget_used']['gpu_job_wall_hours']
    phase['GPU_hours_max']=max(phase['GPU_hours_max'],math.ceil(stage_gpu+hours))
    phase['combined_hours_max']=phase['GPU_hours_max']+phase['CPU_hours_max']
    budget['gpu_job_wall_hours_max']=max(budget['gpu_job_wall_hours_max'],math.ceil(used_budget['gpu_job_wall_hours']+hours+8))
    budget['executed_research_experiments_max']=max(budget['executed_research_experiments_max'],
        used_budget['executed_research_experiments']+further_raw+phase['raw_limits']['evaluation']+6)
    budget['new_workspace_artifacts_gib_max']=max(budget['new_workspace_artifacts_gib_max'],
        math.ceil(used_budget['new_workspace_artifacts_gib']+1.3*growth/GIB+2))
    receipt=BASE/f'FORWARD_BUDGET_{ordinal:03d}.json'
    atomic_json(receipt,{'at':utcnow(),'authority':phase['authority'],'before':before['budget'],'after':budget,
                         'latest_archive':arm['latest_full_archive_audit'],'remaining_decisions':remaining,
                         'prior_charged_seconds':seconds,'later_gpu_hours_forecast':hours})
    phase['budget_amendments'].append(ref(receipt))
    cp=ROOT/f'configs/ac1-native-ppo-{ordinal:03d}.json'
    assert not cp.exists()
    atomic_json(cp,config)
    rp=AUTONOMY/'AC1-approved-configurations.json'
    registry=read_json(rp)
    digest=hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    registry['configs'][digest]=ref(cp)
    atomic_json(rp,registry)
    validate_stage(ROOT,config,policy,state,True,False)
    validate_shared(ROOT,config,state)
    phase['last_prepared_config']=ref(cp)
    used_budget['cpu_job_wall_hours']+=(time.monotonic()-began)/3600
    atomic_json(POLICY,policy)
    atomic_json(STATE,state)
    return cp,ordinal


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--after-run',required=True)
    args=parser.parse_args()
    run=(ROOT/'runs'/args.after_run).resolve()
    assert run.parent==ROOT/'runs'
    with exclusive(AUTONOMY/'ac1-followthrough.lock'):
        atomic_json(BASE/f'FOLLOWTHROUGH_{run.name}.json',{'at':utcnow(),'pid':os.getpid(),
            'created':psutil.Process().create_time(),'original_run':run.name,
            'starts_no_work_until_original_controller_exits_and_archive_is_verified':True,
            'evaluation_arms':['A','AC1'],'fresh_BO3_per_arm':1640})
        for segment in range(3):
            wait_original(run)
            if not (run/'SCIENTIFIC_PPO_STATE_SEALED.json').exists():
                run_script('scripts/seal_PB2_PPO_endpoint.py','--run',run.name)
            if read_json(STATE)['forward_phases']['AC1']['arms']['D']['training_finished']:
                run_script('scripts/ac1_evaluate.py')
                return
            if segment==2:
                raise RuntimeError('Bounded continuation reached; latest original AC1 state is archived')
            cp,ordinal=prepare_next(run)
            run_script('scripts/run_experiment.py','--config',str(cp),'--label',f'ac1-a-coverage-{ordinal:03d}',
                       '--research','--wall-seconds','28800','--hypothesis','Exact latest AC1 continuation to its fixed endpoint')
            run=ROOT/'runs'/read_json(STATE)['last_run_id']


if __name__=='__main__':
    main()
