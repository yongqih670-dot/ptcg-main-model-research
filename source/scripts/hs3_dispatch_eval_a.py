"""Run the first fresh HS3 A evaluation within the ordinary project budget."""
from pathlib import Path
import json
import math
import os
import shutil
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'scripts')]
import psutil
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.storage_profile import ACTIVE, PROJECT
from pb2_hdd4_artifact_job import execute
from pb2_remote_transport import bounded_rpc, render
from hs3_launch_branch_training import AUTONOMY, BASE, AUTH, LOCK, ref, save

SECONDS = 21600
RETURN_SECONDS = 6900


def main():
    began = time.monotonic()
    s = read_json(AUTONOMY/'state.json')
    phase = s['forward_phases']['HS3']
    assert phase['status'] in ('training_complete','A_failed_zero_valid') and not s['active_run_id'] and not LOCK.exists()
    assert phase['authority']==ref(AUTH) and read_json(AUTH)['latest_main_chat_user_storage_authorization']
    assert s['controller_thread_id']==phase['controller_thread_id']
    budget = read_json(AUTONOMY/'policy.json')['budget']
    assert s['budget_used']['executed_research_experiments']+1 <= budget['executed_research_experiments_max']-6
    assert s['budget_used']['cpu_job_wall_hours']+SECONDS/3600 <= budget['cpu_job_wall_hours_max']-budget['cpu_job_wall_hours_reserved_final']

    design_path = BASE/'FRESH_BO3_COMPARISON_DESIGN.json'
    design = read_json(design_path)
    protocol = ref(design_path)
    panel_path = ROOT/design['same_panel_definition']['path']
    assert ref(panel_path)==design['same_panel_definition']
    panel = read_json(panel_path)
    head = read_json(ROOT/phase['result']['path'])['frozen_shared_head']
    assert ref(ROOT/head['path'])==head
    smoke = read_json(BASE/'WINDOWS_ENDPOINT_WIRING_SMOKE.json')
    assert [result['arm'] for result in smoke['arms']]==['A','B','C'] and smoke['formal_BO3']==0
    schedule = BASE/'FRESH_A_SCHEDULE_FROZEN.json'
    schedule_data = {'protocol':protocol,'tasks':design['fresh_tasks'],
        'policy_seed':design['same_targets_and_policy_seed_across_arms'],'opponents':panel['opponents'],
        'policies':{'A':design['D_original']},'weights':design['weights'],'future_B_and_C_frozen_shared_head':head,
        'old_game_results_used':0,'pilot_game_results_used':0}
    if schedule.exists():
        assert read_json(schedule)==schedule_data
    else:
        atomic_json(schedule,schedule_data)

    paths = {f.relative_to(ROOT).as_posix():f for f in (ROOT/'ptcg_lab').rglob('*.py')}
    worker = ROOT/'scripts/pf1_evaluation_worker.py'
    refs = [ref(worker),ref(ROOT/'ptcg_lab/evaluate.py'),ref(ROOT/'ptcg_lab/public_agent.py'),
            ref(ROOT/'ptcg_lab/public_cg/metadata.json')]
    for item in [protocol,ref(schedule),*refs]:
        paths[item['path']]=ROOT/item['path']
    folders = {design['D_original']['path'],*(x['policy']['path'] for x in panel['opponents'].values())}
    for folder in sorted(folders):
        for item in (ROOT/folder).rglob('*'):
            if item.is_file() and '__pycache__' not in item.parts and item.suffix!='.pyc':
                paths[item.relative_to(ROOT).as_posix()]=item

    previous = s['forward_phases']['PF1']
    prior_a = ROOT/'runs'/previous['evaluation_progress']['D']['last_run_id']
    observed = read_json(prior_a/'ARTIFACT_SOURCE_IDENTITY.json')['bytes']
    nprev = read_json(prior_a/'metrics.json')['new_BO3_this_raw']
    target_return = math.ceil(observed*1640/nprev)
    logical_inputs = sum(f.stat().st_size for f in paths.values())
    planned_local = math.ceil(2.6*target_return)+256*2**20
    growth = logical_inputs+planned_local
    assert shutil.disk_usage(ROOT).free - planned_local >= 20*2**30
    assert s['budget_used']['new_workspace_artifacts_gib']+planned_local/2**30 <= budget['new_workspace_artifacts_gib_max']

    rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_hs3-eval_A_'+uuid.uuid4().hex[:6]
    run=ROOT/'runs'/rid
    run.mkdir()
    config={**read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),'PF1_live_control_retry':True}
    old = read_json(ROOT/previous['prediction_storage_profile']['path'])
    control = ACTIVE+'/jobs/'+previous['last_evaluation_run_id']+'/control'
    query = render('''import json,sys,shutil
sys.path.insert(0,CONTROL)
from ptcg_lab.server_workspace import owned_root,observed_bytes
root=owned_root(ROOT_PATH,PROJECT_ID);used,retained,_=observed_bytes(root,PROFILE,completion_cache=True)
print(json.dumps({'used_bytes':used,'free_bytes':shutil.disk_usage(root).free,'retained_bytes':retained}))
''',CONTROL=control,ROOT_PATH=ACTIVE,PROJECT_ID=PROJECT,PROFILE=old)
    cap = bounded_rpc(config,query,run,time.time()+120,65,True)
    need=math.ceil((cap['used_bytes']+1.3*growth)/(8*2**30))*8*2**30
    assert cap['free_bytes']-math.ceil(1.3*growth)>=20*2**30
    assert need <= cap['used_bytes']+cap['free_bytes']-20*2**30
    profile={**old,'authority':ref(AUTH),'hard_max_bytes':need,'warning_bytes':need-8*2**30,
             'authority_canonical_sha256':sha256(AUTH),'allowed_cases':['HS3_evaluation'],
             'scope':'HS3 actual-need forward CPU evaluation only'}
    path=run/'HS3-EVALUATION-STORAGE.json'
    atomic_json(path,profile)
    atomic_json(run/'STORAGE_ADMISSION.json',{'at':utcnow(),**cap,'scope':ref(AUTH),'logical_staged_inputs':logical_inputs,
        'historic_wire_bytes_per_D_BO3':observed/nprev,'predicted_return_archive_bytes':target_return,
        'required_job_growth_bytes':growth,'amended_server_ceiling_bytes':need,'physical_server_reserve_bytes':20*2**30})

    cache_run = ROOT/'runs'/previous['last_evaluation_run_id']
    cache={'run_id':cache_run.name,'file_map':[x for x in read_json(cache_run/'SOURCE_INPUTS.json')['files'] if x['path'] in paths]}
    prior_ids = phase.get('evaluation_run_ids', [])
    output=(BASE/('eval-A' if not prior_ids else f'eval-A-attempt-{len(prior_ids)+1:03}')).relative_to(ROOT).as_posix()
    deadline=time.time()+SECONDS-15
    os.environ['PTCG_PB2_DEADLINE']=str(deadline)
    params={'forward_phase':'HS3','case':'HS3_evaluation','arm':'A','compute_kind':'cpu','CPU_cores':2,
            'gpu_uuid':'','project_root':ACTIVE,'project_id':PROJECT,'job_seconds_max':SECONDS,
            'work_deadline_unix':deadline-RETURN_SECONDS,'download_seconds_max':RETURN_SECONDS,
            'artifact_bytes_max':4*2**30,'output_folder':output,'protocol':protocol,'schedule':ref(schedule),
            'source_hashes':refs,'hs1_storage_profile':profile,'total_staging_growth_bytes':growth,
            'reserved_future_bytes':growth-logical_inputs,'poll_seconds':15,'allow_partial_evaluation':True,
            'allow_existing_output_prefix':True,'mutable_output_filenames':['metrics.json']}
    identity={'run_id':rid,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu','limit_seconds':SECONDS}
    with LOCK.open('x') as stream:
        json.dump(identity,stream)
    phase.update(status='A_evaluation',evaluation_storage_profile=ref(path),evaluation_run_ids=[*prior_ids,rid],
                 comparison_design=protocol,completed_A_BO3=0)
    s.update(current_phase='HS3_A_EVALUATION',active_run_id=rid,active_job=identity,
             next_action='Archive the fresh first A tranche and continue the prespecified complete BO3 comparison.')
    s.pop('pending_HS3_training',None)
    s['budget_used']['executed_research_experiments']+=1
    s['research_stage']['regular_raw_runs']+=1
    atomic_json(run/'REGISTRATION.json',{'at':utcnow(),'legacy_results_reused':False,
                                         'identity':identity,'original_deadline_unix':deadline})
    save(s)
    metrics=execute(ROOT,run,config,params,paths,worker.relative_to(ROOT).as_posix(),[output],[cache])
    assert metrics['arm']=='A' and metrics['series_returned']==metrics['new_BO3_this_raw']
    elapsed=time.monotonic()-began
    atomic_json(run/'attempts.json',[{'attempt':1,'result':'completed','counted_execution_seconds':elapsed}])
    errors = metrics['summary']['errors']
    if errors:
        phase.update(status='A_failed_zero_valid' if metrics['series_returned']==errors else 'A_error_hold',
                     completed_A_BO3=metrics['series_returned']-errors,A_metrics=ref(run/'metrics.json'))
    else:
        phase.update(status='A_complete' if metrics['complete'] else 'A_partial_archived',
                     completed_A_BO3=metrics['series_returned'],A_metrics=ref(run/'metrics.json'))
    s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
    actual_local=sum(f.stat().st_size for folder in (run,ROOT/output) for f in folder.rglob('*') if f.is_file())
    s['budget_used']['new_workspace_artifacts_gib']+=actual_local/2**30
    s.update(active_run_id=None,active_job=None,
             next_action='Diagnose retained HS3 evaluation error before reuse.' if errors else 'Continue frozen HS3 at the next unplayed slot.')
    save(s)
    assert read_json(LOCK)['run_id']==rid
    LOCK.unlink()
    print(json.dumps({'run_id':rid,'A_metrics':metrics}),flush=True)
    if errors:
        raise RuntimeError('Retained actual HS3 evaluation error')


if __name__ == '__main__':
    main()
