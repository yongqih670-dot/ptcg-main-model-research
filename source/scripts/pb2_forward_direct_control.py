"""Disable the optional mutable-control cache and reuse the original zero state."""
from pathlib import Path
import hashlib,json,sys,time

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow

def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}

def main():
    began=time.monotonic();sp=ROOT/'research/autonomy/state.json';s=read_json(sp);ph=s['forward_phases']['PB2']
    if s.get('active_job') or s.get('active_run_id'):raise ValueError('Original controller must be idle')
    source=ROOT/'runs/20261111T124308Z_pb2-opponent-bc-science-004_05a826'
    terminal=read_json(source/'remote-terminal.json');props=terminal['service_properties']
    observed=read_json(source/'LIVE-BC-OBSERVATION.json')
    if (props['ExecMainStatus']!='1' or props['ControlGroup'] or observed['model_revision']!=0
            or observed['complete_BO3'] or ph['arms']['OPPONENT_BC']['positive_optimizer_state_exists']):
        raise ValueError('Never replace a positive original scientific state')
    folder=ROOT/'research/autonomy/activations/PB2-coverage-20261111/mutable-control-forward-001';folder.mkdir(exist_ok=False)
    # Exercise the actual uncached control reader, including a new stop command.
    from ptcg_lab.training_control import TrainingControl
    from ptcg_lab.pb2_framework import SWITCHES
    if SWITCHES['control_cache']:raise ValueError('Mutable cache still enabled')
    probe=folder/'cpu-control';probe.mkdir()
    control=TrainingControl(probe,probe.name,1,time.time()+60,lambda *a,**k:None,optimizations=SWITCHES)
    for sequence,command in enumerate(['run','pause','run','stop']):
        row={'run_id':probe.name,'lease_epoch':1,'sequence':sequence,'command':command,'reason':'Actual direct control reader probe'}
        atomic_json(probe/'resource-training-control.json',row)
        if control.request('resource-training-control.json')!=row:raise ValueError('Fresh control not observed')
    if control._json_evidence is not None:raise ValueError('Cached mutable control remains')
    check=folder/'DIRECT_CONTROL_CPU.json'
    atomic_json(check,{'at':utcnow(),'complete':True,'actual_run_pause_run_stop_observed':True,
        'resource_identity_sequence_and_envelope_checks_unchanged':True,'optional_cache_disabled_only':True,
        'GPU_engineering_raw':0,'science_optimizer_updates':0})
    failure=source/'ZERO_UPDATE_CONTROL_READ_FAILURE_SEALED.json'
    atomic_json(failure,{'at':utcnow(),'complete':True,'terminal':ref(source/'remote-terminal.json'),
        'payload_log':ref(source/'remote-results/payload.log'),'original_attempts':ref(source/'attempts.json'),
        'received_original_zero_checkpoint':ref(source/'LIVE-BC-OBSERVATION.json'),
        'failed_in_baseline_validation_before_any_optimizer_call':True,'actual_received_model_revision':0,
        'source_exit1_empty_cgroup':True,'all_original_fees_and_data_preserved':True})
    config=read_json(source/'config.json')
    from ptcg_lab.pb2_server import trial_source_files
    from ptcg_lab.pb2_scope import AUTH
    sources=trial_source_files(ROOT,ROOT,config)
    runtime=folder/'PB2-runtime-candidate-006.json'
    atomic_json(runtime,{'at':utcnow(),'authority':AUTH,'optimizations':SWITCHES,
        'runtime_sources':{n:hashlib.sha256(b).hexdigest() for n,b in sources.items()},
        'only_runtime_change':'PB2 optional control_cache disabled; original atomic direct read and all command validation retained',
        'previous_manifest':ph['current_runtime_candidate'],'numerical_algorithms_and_science_unchanged':True})
    previous=ROOT/config['PB2_acceptance_bundle']['path'];proof=read_json(previous)
    proof.update(at=utcnow(),framework_v3_manifest_sha256=sha256(runtime),previous_evidence=ref(previous),
        mutable_control_direct_read=ref(check))
    proofpath=folder/'OPPONENT_FORWARD_REUSE_006.json';atomic_json(proofpath,proof)
    config.update(framework_v3_manifest=ref(runtime),PB2_acceptance_bundle=ref(proofpath))
    cp=ROOT/'configs/pb2-opponent-bc-science-006.json'
    if cp.exists():raise FileExistsError(cp)
    atomic_json(cp,config)
    registry_path=ROOT/'research/autonomy/PB2-approved-configurations.json';registry=read_json(registry_path)
    digest=hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    registry['configs'][digest]={**ref(cp),'role':'OPPONENT_BC','original_zero_only':True,'failed_zero_start':source.name}
    atomic_json(registry_path,registry)
    ph.update(current_runtime_candidate=ref(runtime),supervised_difference_acceptance=ref(proofpath),
        last_prepared_config=ref(cp),latest_failed_zero_start=ref(failure))
    from ptcg_lab.pb2_scope import validate_stage
    validate_stage(ROOT,config,read_json(ROOT/'research/autonomy/policy.json'),s,True,False)
    fee=folder/'CPU_ACCOUNTING.json';cost=time.monotonic()-began+30+observed['observer_CPU_seconds_pending']
    atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'new_raw':0,'GPU_seconds':0,
        'includes_original_observer_pending_seconds':observed['observer_CPU_seconds_pending'],
        'observer_pending_booked_from_immutable_snapshot':ref(source/'LIVE-BC-OBSERVATION.json'),
        'conservative_code_preparation_seconds':30})
    s['budget_used']['cpu_job_wall_hours']+=cost/3600;ph['support_CPU_receipts'].append(ref(fee))
    ph['CPU_seconds_charged']=(s['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
    ph['next_action']='Launch fixed original993BO3 shared opponent pass with direct atomic control reads and cached exact inputs; no new GPU engineering.'
    s.update(updated_at=utcnow(),last_completed_action='Disabled optional mutable control cache after real zero-update race; original stop/identity checks retained',next_action=ph['next_action'])
    atomic_json(sp,s)
    lp=ROOT/'research/autonomy/latest-continuation.json';latest=read_json(lp)
    latest.update(at=utcnow(),PB2=ph,budget_snapshot=s['budget_used'],active_run_id=None,active_job_identity=None,
        next_action=ph['next_action'],PB2_current_scientific_state={'registered_run_id':source.name,'actual_optimizer_steps':0,
            'failed_before_any_positive_step':True,'original_zero_retained':True})
    atomic_json(lp,latest)
    print(json.dumps({'config':ref(cp),'changed_source_count':len(sources),'CPU_seconds':cost,'new_engineering_raw':0}))

if __name__=='__main__':main()
