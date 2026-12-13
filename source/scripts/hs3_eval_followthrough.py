"""Continue the frozen HS3 A/B/C evaluation with one bounded job at a time."""
from dataclasses import dataclass
from datetime import datetime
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
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, read_series, sha256, utcnow
from ptcg_lab.storage_profile import ACTIVE, PROJECT
from scripts.hs3_launch_branch_training import AUTONOMY, AUTH, BASE, LOCK, ref, save
from pb2_hdd4_artifact_job import collect, execute
from pb2_remote_transport import bounded_rpc, render
from hs3_local_endpoint_smoke import endpoint_specs

ARMS = ('A','B','C')
TARGET = 1640
MAX_TICKET = 21600
AUTH_EVAL = AUTONOMY/'authorizations/HS3-evaluation-compute-confirmed-20261121.json'
WORKER = ROOT/'scripts/pf1_evaluation_worker.py'
INVALID_INITIAL = '20261120T162629Z_hs3-eval_A_5971b8'
POLICY = AUTONOMY/'policy.json'


@dataclass(frozen=True)
class EvaluationVariant:
    base: Path
    phase_name: str
    arms: tuple[str, ...]
    run_marker: str


ORIGINAL = EvaluationVariant(BASE,'HS3',ARMS,'hs3-eval')


def get_authority(state, variant=ORIGINAL):
    phase = state['forward_phases'][variant.phase_name]
    assert state['controller_thread_id']==phase['controller_thread_id']
    if variant.phase_name=='AC1':
        assert not state.get('current_user_pause') and not phase.get('user_stop')
        authority=phase['evaluation_compute_authority']
        assert authority==phase['authority']==ref(ROOT/authority['path'])
        assert ref(ROOT/phase['comparison_design']['path'])==phase['comparison_design']
        seal=phase['arms']['D']['latest_state_seal']
        assert ref(ROOT/seal['path'])==seal and read_json(ROOT/seal['path'])['complete']
        assert read_json(ROOT/phase['comparison_design']['path'])['fresh_BO3_per_arm']==TARGET
        return phase
    if variant.phase_name=='HS3_CPLUS':
        authority=phase['evaluation_compute_authority']
        expected=phase.get('retest_authority',phase['authority'])
        assert authority==expected==ref(ROOT/authority['path'])
        signed=read_json(ROOT/authority['path'])
        if 'retest_authority' in phase:
            gate=variant.base/'terminal-retest-20261122/OFFLINE_GATE_RETEST.json'
            assert phase['retest_gate']==ref(gate)
            verdict=read_json(gate)
            assert verdict['protocol']==phase['retest_protocol'] and verdict['gate']==signed['fixed_endpoint']
            assert verdict['old_offline_report']==phase['offline_gate']==signed['prior_offline_gate']
            assert ref(ROOT/verdict['gate']['path'])==verdict['gate']
            assert verdict.get('reserve_amendment')==phase.get('retest_reserve')
        else:
            gate=variant.base/'OFFLINE_GATE_REPORT.json'
            assert phase['offline_gate']==ref(gate)
            verdict=read_json(gate)
        assert signed['conditional_on_offline_gate'] and signed['new_BO3_per_arm']==TARGET
        assert tuple(signed['new_arms'])==variant.arms and signed['budget_by_measured_need']
        assert verdict['passed']
        return phase
    assert phase['evaluation_compute_authority']==ref(AUTH_EVAL)
    authority = read_json(AUTH_EVAL)
    assert authority['evaluated_frozen_BO3']==3*TARGET and authority['auto_future_measured_need_budget_amendments']
    return phase


def freeze_schedules(state):
    phase = get_authority(state)
    protocol = phase['comparison_design']
    assert phase['training_archived']==ref(BASE/'DUAL_GPU_TRAINING_ARCHIVED.json')
    assert protocol==ref(BASE/'FRESH_BO3_COMPARISON_DESIGN.json')
    design = read_json(ROOT/protocol['path'])
    assert phase['evaluation_native_linux']==ref(BASE/'LINUX_PAIRED_NATIVE_REAL_ROOT_ACCEPTED.json')
    assert read_json(ROOT/phase['evaluation_native_linux']['path'])['common_root_and_repeated_complete_grids_exact_on_Linux']
    library = BASE/'hs3_pair_linux.so'
    assert ref(library)==read_json(BASE/'LINUX_PAIRED_NATIVE_PREPARED.json')['binary']
    assert design['same_panel_definition']==ref(ROOT/design['same_panel_definition']['path'])
    panel = read_json(ROOT/design['same_panel_definition']['path'])
    agents = endpoint_specs(design,library)
    unvarying = {'protocol':protocol,'tasks':design['fresh_tasks'],'weights':design['weights'],
                 'policy_seed':design['same_targets_and_policy_seed_across_arms'],'opponents':panel['opponents'],
                 'old_game_results_used':0,'pilot_game_results_used':0}
    a = BASE/'FRESH_A_SCHEDULE_FROZEN.json'
    assert read_json(a)=={**unvarying,'policies':{'A':agents['A']},'future_B_and_C_frozen_shared_head':agents['B']['head']}
    bc = BASE/'FRESH_BC_SCHEDULE_FROZEN.json'
    expected = {**unvarying,'policies':{i:agents[i] for i in ('B','C')}}
    if not bc.exists():
        atomic_json(bc,expected)
    assert read_json(bc)==expected
    keys=set(agents['B'])-{'id','posterior_mode'}
    assert all(agents['B'][k]==agents['C'][k] for k in keys)
    return {'A':ref(a),'B':ref(bc),'C':ref(bc)},agents


def accepted_prefix(phase, arm, variant=ORIGINAL):
    """Use only the latest sealed cumulative journal, never the failed A slot."""
    all_ids = phase['evaluation_run_ids']
    rows=[]
    for rid in all_ids:
        if rid==INVALID_INITIAL or f'_{variant.run_marker}_{arm}_' not in rid:
            continue
        run = ROOT/'runs'/rid
        assert (run/'metrics.json').exists() and (run/'ARTIFACT_DOWNLOAD.json').exists()
        m = read_json(run/'metrics.json')
        assert m['arm']==arm
        if any(m['summary'][key] for key in ('errors','invalid_actions','timeouts','internal_random_fallbacks')):
            raise RuntimeError(f'Preserve and diagnose the committed error in {rid}')
        rows.append((run,m))
    if not rows:
        return None,0,variant.base/f'eval-{arm}'
    run,m=rows[-1]
    folder=ROOT/read_json(run/'SOURCE_INPUTS.json')['parameters']['output_folder']
    observed=read_series(folder/'series.jsonl')
    assert len(observed)==m['series_returned'] and {x['series_id'] for x in observed}==set(range(len(observed)))
    assert all(x['result'] in ('win','loss','draw') and x['statuses']==['DONE','DONE']
               and not x['policy_invalid_count'] and not x['internal_random_fallback_count'] for x in observed)
    if len(rows)>1:
        assert rows[-2][1]['series_returned']+m['new_BO3_this_raw']==len(observed)
    return run,len(observed),folder


def rates(state, records, variant=ORIGINAL):
    initial=read_json(BASE/'EVALUATION_REMAINING_PROJECT_QUOTA_PROPOSAL.json')
    previous=state['forward_phases']['PF1']['evaluation_progress']['D']['last_run_id']
    link=read_json(ROOT/'runs'/previous/'RESUMED_TRANSFER.json')
    rate=link['bytes']/max(1.,link['seconds'])
    per_game=link['bytes']/read_json(ROOT/'runs'/previous/'metrics.json')['new_BO3_this_raw']
    starts={}
    for arm,(prior,_,_) in records.items():
        search_arm=arm!='A' and variant.phase_name!='AC1'
        native=1.12*(initial['reference_native_D_seconds_per_BO3']+(initial['search_overhead_estimate_conservative_seconds_per_BO3'] if search_arm else 0.))
        wire=per_game*(1.3 if search_arm else 1.)
        if prior is None and variant.phase_name=='HS3_CPLUS':
            archive=state['forward_phases']['HS3'][('A' if arm=='A' else 'C')+'_metrics']
            prior=(ROOT/archive['path']).parent
        if prior:
            m=read_json(prior/'metrics.json')
            transfer_path=prior/'RESUMED_TRANSFER.json'
            if not transfer_path.exists():
                transfer_path=next(prior.glob('evaluation-reattach/*/RESUMED_TRANSFER.json'))
            transfer=read_json(transfer_path)
            net=read_json(prior/'attempts.json')[0]['counted_execution_seconds']
            n=m['new_BO3_this_raw']
            if n>=64:
                native=max(2.,1.2*(net-transfer['seconds'])/n)
                wire=max(1.,1.15*transfer['bytes']/n)
                if transfer['seconds']>=40:
                    rate=min(rate,transfer['bytes']/transfer['seconds'])
        starts[arm]=[native,wire]
    return {a:{'cpu_seconds_per_BO3':n,'wire_bytes_per_BO3':w,'wire_Bps':rate} for a,(n,w) in starts.items()}


def next_ticket(remaining, rate):
    raw_time=rate['cpu_seconds_per_BO3']
    return_time=1.25*rate['wire_bytes_per_BO3']/rate['wire_Bps']
    max_games=math.floor((MAX_TICKET-650)/(raw_time+return_time))
    if max_games<=0:
        raise RuntimeError('Measured segment throughput does not fit one complete BO3 and its archive')
    count=min(remaining,max_games)
    return_seconds=max(600,math.ceil(return_time*count)+180)
    ticket=min(MAX_TICKET,max(1300,math.ceil(count*raw_time)+return_seconds+450))
    return count,ticket,return_seconds


def book_forward_needs(state, records, projections, planned_local, variant=ORIGINAL):
    phase=get_authority(state,variant)
    policy=read_json(POLICY)
    budget=policy['budget']
    remaining_raw=0
    cpu=0.
    for arm,(_,done,_) in records.items():
        if done==TARGET:
            continue
        plan=projections[arm]
        remaining=TARGET-done
        n,ticket,_=next_ticket(remaining,plan)
        remaining_raw+=math.ceil(remaining/n)
        cpu+=max(ticket,remaining/n*ticket)
    needed_raw=state['budget_used']['executed_research_experiments']+max(1,remaining_raw)+6
    needed_cpu=math.ceil(state['budget_used']['cpu_job_wall_hours']+1.3*cpu/3600+budget['cpu_job_wall_hours_reserved_final'])
    needed_local=math.ceil((state['budget_used']['new_workspace_artifacts_gib']+1.3*planned_local/2**30)/8)*8
    old={key:budget[key] for key in ('executed_research_experiments_max','cpu_job_wall_hours_max','new_workspace_artifacts_gib_max')}
    new={key:max(value,v) for (key,value),v in zip(old.items(),[needed_raw,needed_cpu,needed_local])}
    if old!=new:
        path=variant.base/f'FORWARD_EVAL_BUDGET_{time.time_ns()}.json'
        atomic_json(path,{'at':utcnow(),'authority':phase['evaluation_compute_authority'],'before':old,'after':new,
            'unplayed_frozen_BO3':{a:TARGET-x[1] for a,x in records.items()},'initial_or_measured_rates':projections,
            'forecast_remaining_raw':remaining_raw,'forecast_remaining_job_seconds':cpu,
            'protected_final_GPU_CPU_raw':[8,12,6],'new_games_added_to_plan':0})
        budget.update(new)
        phase.setdefault('evaluation_budget_amendments',[]).append(ref(path))
        atomic_json(POLICY,policy)
        save(state)
    return budget


def dispatch(arm, schedules, agents, variant=ORIGINAL):
    started=time.monotonic()
    state=read_json(AUTONOMY/'state.json')
    phase=get_authority(state,variant)
    assert not state['active_run_id'] and not LOCK.exists()
    records={a:accepted_prefix(phase,a,variant) for a in variant.arms}
    previous,done,output=records[arm]
    if done==TARGET:
        return True
    projections=rates(state,records,variant)
    n,ticket,return_seconds=next_ticket(TARGET-done,projections[arm])
    schedule_ref=schedules[arm]
    schedule=read_json(ROOT/schedule_ref['path'])
    design_ref=phase['comparison_design']
    files={p.relative_to(ROOT).as_posix():p for p in (ROOT/'ptcg_lab').rglob('*.py')}
    refs=[ref(p) for p in (WORKER,ROOT/'ptcg_lab/evaluate.py',ROOT/'ptcg_lab/public_agent.py',ROOT/'ptcg_lab/public_cg/metadata.json')]
    if arm!='A' and variant.phase_name!='AC1':
        refs.extend(agents[arm][k] for k in ('head','training_protocol','predictor','paired_library'))
    if 'advantage_gate' in agents[arm]:
        refs.append(agents[arm]['advantage_gate'])
    for item in [design_ref,schedule_ref,*refs]:
        assert sha256(ROOT/item['path'])==item['sha256']
        files[item['path']]=ROOT/item['path']
    folders={agents[arm]['path'],*(o['policy']['path'] for o in schedule['opponents'].values())}
    for folder in folders:
        for p in (ROOT/folder).rglob('*'):
            if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc':
                files[p.relative_to(ROOT).as_posix()]=p
    inherited=[]
    old_local_bytes=0
    if output.exists():
        assert previous
        for p in output.rglob('*'):
            if p.is_file():
                rel=p.relative_to(ROOT).as_posix()
                files[rel]=p
                old_local_bytes+=p.stat().st_size
                if p.name not in ('metrics.json','series.jsonl'):
                    inherited.append({**ref(p),'bytes':p.stat().st_size})
    planned=math.ceil(2.6*n*projections[arm]['wire_bytes_per_BO3'])+256*2**20
    growth=planned+sum(p.stat().st_size for p in files.values())
    assert shutil.disk_usage(ROOT).free-math.ceil(1.3*planned) >= 20*2**30
    cap=book_forward_needs(state,records,projections,planned,variant)
    assert state['budget_used']['executed_research_experiments']+1 <= cap['executed_research_experiments_max']-6
    assert state['budget_used']['cpu_job_wall_hours']+ticket/3600 <= cap['cpu_job_wall_hours_max']-cap['cpu_job_wall_hours_reserved_final']

    rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+f'_{variant.run_marker}_{arm}_'+uuid.uuid4().hex[:6]
    run=ROOT/'runs'/rid
    run.mkdir()
    config={**read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),'PF1_live_control_retry':True}
    reference_id=state['forward_phases']['PF1']['last_evaluation_run_id']
    old=read_json(ROOT/phase['evaluation_storage_profile']['path'])
    query=render('''import json,shutil,sys
sys.path.insert(0,CONTROL)
from ptcg_lab.server_workspace import owned_root,observed_bytes
root=owned_root(ROOT_PATH,PROJECT_ID);used,retained,_=observed_bytes(root,PROFILE,completion_cache=True)
print(json.dumps({'used_bytes':used,'free_bytes':shutil.disk_usage(root).free,'retained_bytes':retained}))
''',CONTROL=ACTIVE+'/jobs/'+reference_id+'/control',ROOT_PATH=ACTIVE,PROJECT_ID=PROJECT,PROFILE=old)
    observed=bounded_rpc(config,query,run,time.time()+100,65,True)
    future=math.ceil(1.3*growth)
    assert observed['free_bytes']-future>=20*2**30
    ceiling=math.ceil((observed['used_bytes']+future)/(8*2**30))*8*2**30
    assert ceiling<=observed['used_bytes']+observed['free_bytes']-20*2**30
    profile={**old,'hard_max_bytes':ceiling,'warning_bytes':ceiling-8*2**30}
    storage=run/'HS3-EVALUATION-STORAGE.json'
    atomic_json(storage,profile)
    atomic_json(run/'STORAGE_ADMISSION.json',{'at':utcnow(),'scope':phase.get('retest_authority',phase['authority']),**observed,
        'measured_growth_estimate_bytes':growth,'ceiling_bytes':ceiling,'physical_reserve_bytes':20*2**30,
        'remaining_slots_this_ticket_max':n})
    cache_run=ROOT/'runs'/reference_id
    caches=[{'run_id':reference_id,'file_map':[x for x in read_json(cache_run/'SOURCE_INPUTS.json')['files'] if x['path'] in files]}]
    if variant.phase_name=='HS3_CPLUS':
        prior_c=(ROOT/state['forward_phases']['HS3']['C_metrics']['path']).parent
        caches.append({'run_id':prior_c.name,'file_map':[x for x in read_json(prior_c/'SOURCE_INPUTS.json')['files'] if x['path'] in files]})
    if previous:
        caches.append({'run_id':previous.name,'file_map':inherited})
    deadline=time.time()+ticket-15
    os.environ['PTCG_PB2_DEADLINE']=str(deadline)
    p={'forward_phase':variant.phase_name,'case':'HS3_evaluation','arm':arm,'compute_kind':'cpu','CPU_cores':2,
       'gpu_uuid':'','project_root':ACTIVE,'project_id':PROJECT,'job_seconds_max':ticket,
       'work_deadline_unix':deadline-return_seconds,'download_seconds_max':return_seconds,
       'artifact_bytes_max':4*2**30,'output_folder':output.relative_to(ROOT).as_posix(),
       'protocol':design_ref,'schedule':schedule_ref,'source_hashes':refs,'hs1_storage_profile':profile,
       'total_staging_growth_bytes':growth,'reserved_future_bytes':planned,'poll_seconds':15,
       'allow_partial_evaluation':True,'maximum_new_BO3_this_raw':n,
       'allow_existing_output_prefix':True,'mutable_output_filenames':['metrics.json']}
    mark={'run_id':rid,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu','limit_seconds':ticket}
    with LOCK.open('x') as f:
        json.dump(mark,f)
    phase['evaluation_storage_profile']=ref(storage)
    phase['evaluation_run_ids'].append(rid)
    phase['status']=arm+'_evaluation'
    state['budget_used']['executed_research_experiments']+=1
    state['research_stage']['regular_raw_runs']+=1
    state.update(current_phase=f'{variant.phase_name}_{arm.upper()}_EVALUATION',active_run_id=rid,active_job=mark,
                 next_action=f'Archive fresh {arm} BO3 and continue the frozen comparison.')
    atomic_json(run/'REGISTRATION.json',{'at':utcnow(),'owner':mark,'original_deadline_unix':deadline,
        'original_work_deadline_unix':p['work_deadline_unix'],'prior_archived_slots':done,
        'prior_run_id':previous.name if previous else None,'prior_local_bytes':old_local_bytes,
        'authority':phase['evaluation_compute_authority']})
    save(state)
    m=execute(ROOT,run,config,p,files,WORKER.relative_to(ROOT).as_posix(),[p['output_folder']],caches)
    complete_segment(run,state,m,arm,done,output,old_local_bytes,time.monotonic()-started,variant=variant)
    return m['complete']


def complete_segment(run,state,m,arm,done,output,old_local_bytes,elapsed,*,reattached=False,variant=ORIGINAL):
    phase=get_authority(state,variant)
    assert m['arm']==arm and m['series_returned']==done+m['new_BO3_this_raw']
    count=m['series_returned']
    error=any(m['summary'][key] for key in ('errors','invalid_actions','timeouts','internal_random_fallbacks'))
    atomic_json(run/'attempts.json',[{'attempt':1,'result':'failed' if error else 'completed',
        'counted_execution_seconds':elapsed,'archive_completed':True,'scientifically_usable':not error,
        'reconciled_from_original_service':reattached}])
    state['budget_used']['cpu_job_wall_hours']+=elapsed/3600
    bytes_now=sum(p.stat().st_size for folder in (run,output) for p in folder.rglob('*') if p.is_file())
    state['budget_used']['new_workspace_artifacts_gib']+=max(0,bytes_now-old_local_bytes)/2**30
    if not error:
        phase['completed_'+arm+'_BO3']=count
    phase[arm+'_metrics']=ref(run/'metrics.json')
    phase['status']=(arm+'_error_hold') if error else arm+('_complete' if m['complete'] else '_partial_archived')
    state.update(active_run_id=None,active_job=None,
                 next_action='Diagnose archived evaluation failure.' if error else 'Continue next frozen slot.')
    save(state)
    assert read_json(LOCK)['run_id']==run.name
    LOCK.unlink()
    print(json.dumps({'arm':arm,'run':run.name,'archived_BO3':count,'errors':m['summary']['errors']}),flush=True)
    if error or count<=done:
        raise RuntimeError('Preserve the exact archived outcome and diagnose before dispatching another segment')


def reattach(variant=ORIGINAL, schedules=None):
    """Finish collecting the original job if its registered local owner has exited."""
    from scripts.pf1_eval_reattach import assert_exited, bind_existing

    state=read_json(AUTONOMY/'state.json')
    phase=get_authority(state,variant)
    rid=state['active_run_id']
    assert rid and rid in phase['evaluation_run_ids']
    original=read_json(LOCK)
    assert original==state['active_job'] and original['run_id']==rid and original['compute_kind']=='cpu'
    assert_exited(original)
    run=ROOT/'runs'/rid
    reg=read_json(run/'REGISTRATION.json')
    inputs=read_json(run/'SOURCE_INPUTS.json')
    p=inputs['parameters']
    arm=p['arm']
    schedules=freeze_schedules(state)[0] if schedules is None else schedules
    assert arm in variant.arms and p['schedule']==schedules[arm]
    assert p['forward_phase']==variant.phase_name and p['case']=='HS3_evaluation' and p['project_id']==PROJECT
    assert p['job']==ACTIVE+'/jobs/'+rid and p['deadline_unix']==reg['original_deadline_unix']
    assert sha256(run/'frozen-inputs.zip')==inputs['zip_sha256']
    handle=read_json(run/'remote-job.json')
    assert handle['unit']==f"ptcg-hybrid-prepare-cpu-{rid.rsplit('_',1)[1]}.service"
    audit=run/'evaluation-reattach'/str(time.time_ns())
    audit.mkdir(parents=True)
    config={**read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),'PF1_live_control_retry':True}
    first=bind_existing(run,p,handle,config,audit)
    local={**original,'pid':os.getpid(),'created':psutil.Process().create_time()}
    proof=audit/'ATTACHMENT.json'
    atomic_json(proof,{'at':utcnow(),'original_local_owner':original,'new_local_owner':local,'handle':handle,
                       'source_inputs':ref(run/'SOURCE_INPUTS.json'),'deadline_unix':p['deadline_unix'],
                       'starts_new_remote_service':False,'observed_BO3':(first.get('progress') or {}).get('series_returned',0)})
    phase.setdefault('evaluation_attachments',[]).append(ref(proof))
    state['active_job']=local
    atomic_json(LOCK,local)
    save(state)
    m=collect(ROOT,run,config,p,handle,[p['output_folder']],audit=audit)
    elapsed=time.time()-datetime.fromisoformat(reg['at']).timestamp()
    complete_segment(run,state,m,arm,reg.get('prior_archived_slots',0),ROOT/p['output_folder'],
                     reg.get('prior_local_bytes',0),elapsed,reattached=True,variant=variant)


def main():
    stop=time.monotonic()+68*3600
    with exclusive(AUTONOMY/'hs3-evaluation-sequence.lock'):
        if sys.argv[1:]==['--reattach']:
            reattach()
        elif sys.argv[1:]:
            raise SystemExit('Usage: hs3_eval_followthrough.py [--reattach]')
        schedules,agents=freeze_schedules(read_json(AUTONOMY/'state.json'))
        for arm in ARMS:
            while True:
                if time.monotonic()+MAX_TICKET>=stop:
                    raise TimeoutError('Original finite local controller window reached')
                if dispatch(arm,schedules,agents):
                    break
        from scripts.hs3_report import report
        report()


if __name__=='__main__':
    main()
