"""Accept only a terminal zero-update restore and bind the frozen evaluation."""
import argparse,copy,io,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from scripts.TR12_acceptance_steps import engineering,ref
from scripts.prepare_ppo_evaluation import bind_config
from ptcg_lab.stage_control import validate_stage_job

def main():
    started=time.monotonic();ap=argparse.ArgumentParser();ap.add_argument('--gpu-run',required=True);args=ap.parse_args()
    sp=ROOT/'research/autonomy/state.json';s=read_json(sp);assert not s.get('active_job') and not (ROOT/'research/autonomy/job.lock').exists()
    validate_no_unreconciled_remote(ROOT,s)
    phase=s['forward_phases']['TR12'];r=ROOT/'runs'/args.gpu_run;assert r.resolve().parent==ROOT/'runs'
    cfg=read_json(r/'config.json');m=read_json(r/'metrics.json');a=read_json(r/'attempts.json')
    assert cfg['hypothesis_id']=='TR12_EARLY_STOP_GPU_ACCEPTANCE' and cfg['parent_acceptance_only'] and cfg['no_training_updates']
    assert len(a)==1 and a[0]['status']=='completed' and a[0]['exit_code']==0
    assert m['complete'] and m['engineering_only'] and m['parent_acceptance_passed'] and m['full_parent_archive_ACKs_verified']
    assert m['optimizer_steps_executed']==m['new_sampled_decisions']==m['new_unique_PPO_trained_decisions']==0
    assert m['unique_PPO_trained_decisions']==106935 and m['pending_decisions_preserved']==6807
    g=m['derived_GPU_restore'];assert g['same_GPU_fresh_process_rng_and_outputs_exact'] and g['sampling_rng_restored_after_probe']
    assert g['optimizer_steps_executed']==0 and g['model_tensors']==127 and g['optimizer_states']==97
    assert g['pending_decisions']==6807 and g['cursor']==cfg['source_point']['cursor'] and m['gpu_index'] in [4,5,6,7]
    assert m['kernel_final']['cpu.max']=='300000 100000' and m['kernel_final']['memory.max']==str(32*2**30)
    from ptcg_lab.archive_ack import validate_ack
    from ptcg_lab.archive_compressed import verify_archive
    from ptcg_lab.volume_interrupted_audit import equal
    import torch
    torch.set_num_threads(2)
    lease=read_json(r/'remote-job.json');archive=r/'online-archive';acks={}
    for p in (archive/r.name/'acks').glob('*.json'):
        ack=read_json(p);validate_ack(ack,r.name,lease['lease_epoch'],ack['object'],ack['sha256'],ack['bytes']);verify_archive(archive,ack);acks[ack['object']]=ack
    index=read_json(r/'remote-results/checkpoint-commits/index.json');assert index['commits']
    cpu=read_json(ROOT/phase['early_stop_recovery']['path']);source=ROOT/cpu['recovery_source_root']
    saved=torch.load(source/cpu['source_point']['checkpoint']['path'],map_location='cpu',weights_only=False)
    for point in index['commits']:
        assert point['cursor']==cpu['source_point']['cursor']
        assert point['pending']==cpu['source_point']['pending']
        for row in [point['checkpoint'],point['prefix'],*point['pending']]:assert acks[row['path']]['sha256']==row['sha256']
        restored=torch.load(io.BytesIO(verify_archive(archive,acks[point['checkpoint']['path']],collect=True)),map_location='cpu',weights_only=False)
        for key in ['model','optimizer','rng','cpu_sampler_rng','updates','archive_state']:assert equal(saved[key],restored[key]),key
    proof={'at':utcnow(),'complete':True,'source_run_id':cpu['source_run_id'],'CPU_recovery':phase['early_stop_recovery'],
        'scope':'full_current_state_byte_recovery_only',
        'historical_checkpoint_cadence':ref(ROOT/'research/autonomy/TR12-checkpoint-cadence-audit.json'),
        'strict600s_durable_publication_compliance_certified':False,'full_unattended_training_route_certified':False,
        'GPU_zero_update_acceptance':ref(r/'metrics.json'),'GPU_terminal':ref(r/'remote-terminal.json'),
        'retained_source_generations':[19,20],'all_local_GPU_ACKs_verified':len(acks),
        'full_model_optimizer_all_RNG_updates_archive_state_equal':True,'pending_decisions':6807,
        'optimizer_steps_executed':0,'new_sampled_decisions':0,'new_unique_PPO_decisions':0,
        'original_target_complete':False,'future_training_forbidden':True}
    out=ROOT/'research/autonomy/engineering/TR12-early-stop-full-recovery-accepted.json';assert not out.exists();atomic_json(out,proof)
    phase['full_early_stop_recovery_acceptance']=ref(out)
    for identity,reason in [
        ('TR12_TERMINAL_ARCHIVE_002','All1480 transferred files independently reverified; original terminal path-membership failure/fees preserved.'),
        ('TR12_EARLY_STOP_FULL_STATE','Failed local metadata alias; preserved and repaired within original cumulative cap/deadline.'),
        ('TR12_EARLY_STOP_FULL_STATE_REPAIR_001','Failed string/int policy-version assertion; preserved and repaired within original cumulative cap/deadline.')]:
        previous=s['research_stage']['engineering_tasks'][identity]
        previous.update(status='closed_original_failure_preserved',closed_at=utcnow(),
                        closure_reason=reason,independent_full_recovery=phase['early_stop_recovery'])
    task=s['research_stage']['engineering_tasks']['TR12_EARLY_STOP_GPU_ACCEPTANCE'];task.update(status='completed',completed_at=utcnow(),result_evidence=ref(r/'metrics.json'))
    endpoint_ref=phase['last_committed_endpoint_spec'];assert sha256(ROOT/endpoint_ref['path'])==endpoint_ref['sha256']
    endpoint=read_json(ROOT/endpoint_ref['path']);assert sha256(ROOT/endpoint['path']/'model.pt')==endpoint['model_sha256']
    pr=read_json(ROOT/s['research_stage']['hypotheses']['TR12']['preregistration_path']);frozen=[]
    for template in pr['evaluation_templates']:
        path=ROOT/template['path'];assert sha256(path)==template['sha256'];c=read_json(path)
        for cell in c['matchups']:
            if cell['candidate']=={'bind':'completed_TR12_endpoint_model_spec'}:cell['candidate']=copy.deepcopy(endpoint)
            for side in ['candidate','reference']:
                for name,digest in cell[side].get('files',{}).items():assert sha256(ROOT/cell[side]['path']/name.replace('\\','/'))==digest
        c.update(training_run_id=cpu['source_run_id'],endpoint_spec=endpoint_ref,protocol=phase['protocol'],
            early_stop_protocol=phase['early_stop_protocol'],full_recovery_acceptance=ref(out),
            endpoint_selection='Last committed version15 at user early stop, selected before independent evaluation; original369941target incomplete.')
        dest=ROOT/'configs/TR12'/('early-stop-primary.json' if c['series_count']==3200 else 'early-stop-development.json')
        bind_config(s,'TR12',c,dest,'User ended training; bind only the last committed early-stop endpoint. Frozen opponents/seeds/counts/weights/settings unchanged.')
        validate_stage_job(ROOT,c,read_json(ROOT/'research/autonomy/policy.json'),s,True,False);frozen.append(c)
    smoke=copy.deepcopy(frozen[0]);smoke.update(hypothesis_id='TR12_EARLY_STOP_SMOKE',series_count=50,policy_seed=2026302800,
        evaluation_stage='TR12_engineering_smoke',success_criteria='Frozen50BO3/25perseat zero errors/invalid/timeout/fallback; score cannot select.')
    smoke['matchups']=[copy.deepcopy(next(c for c in frozen[0]['matchups'] if c['cell_id']=='endpoint-vs-ppo'))];smoke['matchups'][0]['series_count']=50
    engineering(s,smoke,ROOT/'configs/TR12/early-stop-smoke.json')
    s.update(updated_at=utcnow(),status='ready',current_phase='TR12_USER_EARLY_STOP_FULL_RECOVERY_PASSED_EVALUATION_BOUND',
        next_action='Execute frozen50BO3 reliability,3200BO3 primary and2400BO3 development serially within original remaining CPU budgets; then statistical analysis. No training.')
    activation=ROOT/'research/autonomy/activations/TR12-user-early-stop-20261029'
    revision=ROOT/'research/autonomy/current-goal-revision.json';old_revision=activation/'current-goal-revision.before.json'
    assert not old_revision.exists();old_revision.write_bytes(revision.read_bytes())
    receipt=activation/'complete-receipt.json'
    atomic_json(receipt,{'at':utcnow(),'status':'complete','cycle_id':s['research_stage']['cycle_id'],
        'authority':phase['training_stop_authority'],'previous_revision':ref(old_revision),
        'current_goal':ref(ROOT/'research/autonomy/CURRENT_GOAL.md'),'entry_instructions':ref(ROOT/'AGENTS.md'),
        'effective_policy':ref(ROOT/'research/autonomy/policy.json'),'full_recovery':ref(out),
        'Goal_state_unchanged':True,'no_new_controller_Goal_chat_agent_or_heartbeat':True})
    atomic_json(revision,{'at':utcnow(),'revision':'TR12-user-early-stop-recovery-evaluation-20261029',
        'current_goal':ref(ROOT/'research/autonomy/CURRENT_GOAL.md'),'receipt':ref(receipt),
        'previous_revision':ref(old_revision),'goal_id':s['goal_id'],'observed_platform_status':'paused',
        'platform_status_mutated':False,'new_goal_or_controller_created':False,
        'to_thread_id':s['controller_thread_id'],'policy_current_sha256':sha256(ROOT/'research/autonomy/policy.json')})
    s['current_goal_document']=ref(ROOT/'research/autonomy/CURRENT_GOAL.md');s['current_goal_revision_receipt']=ref(receipt)
    # Exact heavy jobs and self-accounting helpers are already charged. Reserve
    # a conservative60s for read-only probes, unit checks, the failed frame
    # preflight and short control helpers whose individual stopwatches were not
    # durably captured. This is explicitly not an exact measured phase time.
    s['budget_used']['cpu_job_wall_hours']+=60/3600
    s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_EARLY_STOP_UNTIMED_LIGHT_HELPERS_CONSERVATIVE_ACCOUNTING',
        'budget_hypothesis_id':'TR12','CPU_seconds':60,
        'basis':'conservative charge for unrecorded light control/probe/check durations; no claimed exact measured time; excludes canonical jobs and already-self-accounted helper scripts'})
    elapsed=time.monotonic()-started;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
    s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_EARLY_STOP_FULL_RECOVERY_AND_EVALUATION_BINDING','budget_hypothesis_id':'TR12','CPU_seconds':elapsed,'evidence':ref(out)})
    atomic_json(sp,s)
    latest=read_json(ROOT/'research/autonomy/latest-continuation.json');latest.update(at=utcnow(),current_phase=s['current_phase'],
        TR12_full_early_stop_recovery=ref(out),independent_evaluation_started=False,budget_snapshot=s['budget_used'],next_action=s['next_action'])
    atomic_json(ROOT/'research/autonomy/latest-continuation.json',latest)
    print({'full_recovery_passed':True,'GPU_ACKs':len(acks),'evaluation_BO3_bound':5650,'proof':ref(out)})
if __name__=='__main__':main()
