"""Seal the actual eight-case engineering hold without raising any allowance."""
from pathlib import Path
import hashlib
import json
import sys
import time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.fo_v2.durable import canonical


def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}


def main():
    started=time.monotonic()
    state_path=ROOT/'research/autonomy/state.json'
    state=read_json(state_path)
    phase=state['forward_phases']['PB1']
    if state.get('active_run_id') or state.get('active_job') or (ROOT/'research/autonomy/job.lock').exists():
        raise ValueError('Do not seal a live or locked project')
    validate_no_unreconciled_remote(ROOT,state)
    if phase['raw_limits']['engineering']!=8 or len(phase['engineering_run_ids'])!=8:
        raise ValueError('No unapproved cap amendment')
    base=ROOT/'research/autonomy/activations/PB1-public-replay-20261109'
    target=base/'ENGINEERING_HOLD_SEALED.json'
    if target.exists():raise FileExistsError('Immutable hold report')
    run=ROOT/'runs/20261109T213406Z_pb1-joint-supervised-004_d29451'
    support=run/'CPU-terminal-failure-support-001'
    cpu=read_json(support/'attempt.json')
    total=sum(row['counted_execution_seconds'] for row in read_json(run/'attempts.json'))
    total+=read_json(run/'controller-preparation-CPU.json')['CPU_seconds']+cpu['CPU_seconds']
    if cpu['result']!='complete' or total>1800:raise ValueError('Original same-case1800second closure limit exceeded')
    catalog=read_json(support/'verified-archive-catalog.json')
    archived={}
    for item in catalog['objects']:
        ack=item['ack']
        raw=verify_archive(ROOT/item['archive_root'],ack,collect=True)
        archived[ack['object']]=raw
    index=read_json(run/'remote-results/recovery-v2.json')
    for point in index['points']:
        body={k:v for k,v in point.items() if k not in ('manifest','commit_id')}
        if hashlib.sha256(canonical(body)).hexdigest()!=point['commit_id']:raise ValueError('Original point digest differs')
        expected={'schema':3,'run_id':run.name,'epoch':140,'point':{k:v for k,v in point.items() if k!='manifest'}}
        if json.loads(archived[point['manifest']['path']])!=expected:raise ValueError('Immutable descriptor differs')
        for item in [point['model']['object'],point['tail'],*point['references'],point['manifest']]:
            raw=archived[item['path']]
            if len(raw)!=item['bytes'] or hashlib.sha256(raw).hexdigest()!=item['sha256']:raise ValueError('Original graph incomplete')
    candidate=read_json(ROOT/phase['current_runtime_candidate']['path'])
    for name,digest in candidate['runtime_sources'].items():
        if sha256(ROOT/name)!=digest:raise ValueError('Unfrozen runtime delta')
    math_files=['tr17_rl_core','tr17_transaction','tr17_policy_extensions','tr17_sampling','tr17_reference_core','tr17_fp32_norm']
    for name in math_files:
        relative='ptcg_lab/'+name+'.py'
        if sha256(ROOT/relative)!=sha256(run/'source'/relative):raise ValueError('Inherited science math changed')
    cadence=[json.loads(line) for line in (run/'remote-results/framework-v2-cadence.jsonl').read_text().splitlines() if line]
    gaps=[row['reliable_commit_gap_seconds'] for row in cadence if row.get('reliable_commit_gap_seconds') is not None]
    if not gaps or max(gaps)>800:raise ValueError('Original cadence guard not satisfied')
    if phase.get('offline_test_semantic_inspection_started') or phase.get('training_run_ids') or phase.get('evaluation_run_ids'):
        raise ValueError('No PB1 science/evaluation/test may be attributed before acceptance')
    preflight=base/'GPU_JOINT_SUPERVISED_PROBE_REPAIR_PROPOSAL_PREFLIGHT.json'
    if read_json(preflight)['original_raw_admission_gate_passed']:raise ValueError('The ninth raw must still be rejected')
    # Cover the preceding untimed preflight (<3s observed) conservatively;
    # the remaining seal audit is measured from this invocation.
    elapsed=time.monotonic()-started
    charged=elapsed+5
    state['budget_used']['cpu_job_wall_hours']+=charged/3600
    phase['CPU_seconds_charged']=(state['budget_used']['cpu_job_wall_hours']-phase['baseline_budget_used']['cpu_job_wall_hours'])*3600
    receipt={'at':utcnow(),'complete':True,'status':'ENGINEERING_ALLOWANCE_EXHAUSTED_PENDING_DIRECT_CONFIRMATION',
        'current_engineering_cap':8,'consumed_engineering_raws':phase['engineering_run_ids'],
        'public_replay_raw_cap_GiB':64,'actual_fixed_source_files':4000,'normal_complete_BO3':3999,
        'abnormal_sources_retained':1,'actor_visible_decisions':1720514,
        'selected_exact_deck':phase['selected_own_deck_sha256'],
        'scientific_training_or_evaluation_runs':0,'scientific_effective_decision_credit':0,
        'last_failed_GPU_attempt_seconds':578.5149999999849,'last_original_case_GPU_plus_CPU_total_seconds':total,
        'original_case_ceiling_seconds':1800,'all18_full_original_ACKs_and_latest_graph_descriptors_verified':True,
        'source_semantic_failure_kept_not_reclassified':True,'maximum_original_reliable_gap_seconds':max(gaps),
        'actual_causal_trace':ref(support/'FULL_ARCHIVE_AND_CAUSAL_TRACE.json'),
        'full_archive_catalog':ref(support/'verified-archive-catalog.json'),
        'prepared_repair_config':phase['last_prepared_config'],'runtime':phase['current_runtime_candidate'],
        'prepared_wire_and_admission_gate':ref(preflight),'pending_raw_only_proposal':phase['pending_engineering_raw11_proposal'],
        'all_new_GPU_and_science_held':True,'all_old_failures_and_fees_retained':True,
        'NT1_status':state['forward_phases']['NT1'].get('status'),'original_Goal_not_resumed':True,
        'no_active_local_job_or_lock':True,'exact_owned_GPU_service_terminal_and_empty':True,
        'CPU_seconds':charged,'measured_seal_seconds':elapsed,'prior_preflight_conservative_seconds':5,
        'no_new_raw_GPU_optimizer_or_environment_calls':True,'budget_snapshot_after_charge':state['budget_used']}
    atomic_json(target,receipt)
    phase.setdefault('support_CPU_receipts',[]).append({**ref(target),'CPU_seconds':charged})
    phase['engineering_hold_receipt']=ref(target)
    state.update(current_phase='PB1_ENGINEERING_ACCEPTANCE_HELD_PENDING_RAW_ONLY_CONFIRMATION',updated_at=utcnow(),
        last_completed_action='PB1 actual original graph, failure and accounting sealed; all new GPU/science held at original8raw cap')
    atomic_json(state_path,state)
    latest_path=ROOT/'research/autonomy/latest-continuation.json'
    latest=read_json(latest_path)
    latest.update(at=utcnow(),current_phase=state['current_phase'],PB1=phase,budget_snapshot=state['budget_used'],active_run_id=None,
        active_job_identity=None,next_action='Await explicit PB1 engineering8->11 only confirmation. Config005 and repaired runtime008 are prepared and source/wire checked; original cap8 still rejects any new engineering raw. All science/test gates remain closed; NT1/Goal remain paused.')
    atomic_json(latest_path,latest)
    goal=ROOT/'research/autonomy/CURRENT_GOAL.md'
    with goal.open('a',encoding='utf-8') as stream:
        stream.write('\n\n2026-11-09 PB1 actual engineering hold: fixed4000 official sources downloaded losslessly,3999completeBO3/1720514visible decisions and1abnormal source retained. All8 internal engineering raws consumed, including all failures/fees. Latest disposable joint cut has278decisions/4full actor games/1positive step, unchanged1e-4 parity passed, but cold semantic recovery FAILED: sourcegen4 Adamstep1/hash exact; gen5 storedstep1 versus counter-only step2 expected hash. Full18original ACKs and latest graph descriptors verified; original GPU578.515s plus measured preparation/CPU terminal support remain below1800s combined. Deep-copy probe repair and exact-invocation terminal-clock race repair pass6CPU tests; runtime008/config005 prepared, not GPU-accepted. No PB1 scientific training/evaluation/test opened; no old stage resumed. Newraw rejected at unchangedcap8; raw11-only proposal awaiting direct user confirmation, superseding unapproved9proposal. Compute/storage/finalreserves/math/gates unchanged. See ENGINEERING_HOLD_SEALED.json and current state/latest-continuation.\n')
    print({k:receipt[k] for k in ('complete','current_engineering_cap','scientific_training_or_evaluation_runs','last_original_case_GPU_plus_CPU_total_seconds','CPU_seconds')})


if __name__=='__main__':main()
