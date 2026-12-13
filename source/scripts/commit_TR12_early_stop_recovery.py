"""Publish audited actual volume and a last-update candidate, preserving failed runs."""
import argparse,copy,shutil,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from scripts.TR12_acceptance_steps import ref
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

def main():
    start=time.monotonic();ap=argparse.ArgumentParser();ap.add_argument('--audit',required=True);a=ap.parse_args()
    sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
    assert not s.get('active_job') and not (ROOT/'research/autonomy/job.lock').exists();validate_no_unreconciled_remote(ROOT,s)
    au=ROOT/'runs'/a.audit;assert au.resolve().parent==ROOT/'runs'
    m=read_json(au/'metrics.json');assert m['complete'] and m['CPU_cold_restore_passed'] and m['optimizer_steps_executed']==0
    assert m['TR12_new_unique_PPO_decisions']==57762 and m['unique_PPO_trained_decisions']==106935 and m['pending_decisions']==6807
    phase=s['forward_phases']['TR12'];source=ROOT/'runs'/m['source_run_id'];assert source.name==phase['training_run_ids'][-1]
    import io,json,torch
    from ptcg_lab.archive_prefix import compact_record
    from ptcg_lab.archive_compressed import verify_archive
    torch.set_num_threads(2)
    saved=torch.load(ROOT/m['recovery_source_root']/m['source_point']['checkpoint']['path'],map_location='cpu',weights_only=False)
    records={r['series_id']:r for r in saved['archive_state']['archived']+saved['archive_state']['live_expected']}
    verified_series={}
    for member in phase['training_run_ids']:
        archive=ROOT/'runs'/member/'online-archive'
        for path in (archive/member/'acks').glob('*.json'):
            ack=read_json(path)
            if not ack['object'].startswith('series/'):continue
            row=json.loads(verify_archive(archive,ack,collect=True));sid=row['series_id']
            assert records[sid]==compact_record(row,ack['sha256']),sid
            if sid in verified_series:assert verified_series[sid]==ack['sha256']
            verified_series[sid]=ack['sha256']
    assert len(verified_series)==366 and 472 not in verified_series
    atomic_json(au/'checkpoint-series-crosscheck.json',{'at':utcnow(),'complete':True,'unique_new_BO3':366,
        'every_actual_summary_matches_checkpoint_archived_or_live_record':True,'all_summary_full_hashes_reverified':True,
        'interrupted472_excluded':True,'optimizer_steps_executed':0})
    folder=ROOT/'research/autonomy/volume-revisions/TR12-user-early-stop-20261029';folder.mkdir()
    ledger=ROOT/'research/autonomy/CURRENT_VOLUME.json';old=read_json(ledger);assert not any(f['hypothesis_id']=='TR12' for f in old['families'])
    backup=folder/'CURRENT_VOLUME.before-TR12.json';backup.write_bytes(ledger.read_bytes())
    revised=copy.deepcopy(old);revised['families'].append({'hypothesis_id':'TR12','canonical_training_family':phase['training_run_ids'][0],
        'training_family_members':phase['training_run_ids'],'scientific_status':'user_early_stop_independent_evaluation_pending',
        'trained_unique_decisions':57762,'PPO_updates':7,'inherited_parent_decisions_not_counted_again':49173,
        'actual_counter_accounting':m['decision_accounting'],'source_run':source.name,
        'endpoint_checkpoint_sha256':m['source_point']['checkpoint']['sha256'],'promotion_eligible':False,
        'new_complete_BO3':m['new_complete_BO3'],'new_complete_games':m['new_complete_games'],'new_sampled_decisions':m['new_sampled_decisions'],
        'unoptimized_tail_decisions':6807,'original_training_target_complete':False,'audit':ref(au/'metrics.json')})
    revised.update(at=utcnow(),actual_unique_training_decisions=old['actual_unique_training_decisions']+57762,
        remaining_unique_training_decisions=max(0,old['goal_unique_actual_PPO_training_decisions']-old['actual_unique_training_decisions']-57762),
        total_committed_PPO_updates=old['total_committed_PPO_updates']+7,
        known_PPO_updates_lower_bound=old['total_committed_PPO_updates']+7,
        scope='Through user-stopped TR12: unique successful first-epoch coverage only; no inherited history, repeated epochs or pending tail counted.',
        decision_accounting=m['decision_accounting'],training_amount_is_not_strength_evidence=True,
        TR12_incremental_audit=ref(au/'metrics.json'),pre_TR12_ledger_preserved=ref(backup))
    atomic_json(ledger,revised);s['scale_ledger']=ref(ledger)
    s.update(actual_project_unique_PPO_trained_decisions=revised['actual_unique_training_decisions'],actual_project_PPO_updates=revised['total_committed_PPO_updates'])
    # The remote run remains an incomplete original experiment. This is an
    # honest terminal summary, not a replacement for its failed attempt.
    terminal_metrics=source/'metrics.json';assert not terminal_metrics.exists()
    rm=read_json(source/'remote-results/trial-metrics.json')
    rm.update(at=utcnow(),complete=False,user_training_stopped=True,original_training_target_complete=False,
        unique_PPO_trained_decisions=106935,updates=15,trained_decisions=112729,
        full_CPU_recovery_passed=True,full_recovery_evidence=ref(au/'metrics.json'),promotion_eligible=False,
        terminal_classification='user_early_stop_after_checkpointed_archive_backpressure',
        original_local_failure_and_cost_preserved=ref(source/'attempts.json'))
    atomic_json(terminal_metrics,rm)
    # Export immutable original frozen model bytes; never re-serialize weights.
    dest=ROOT/'agents/learned/tr12-early-stop-v15';assert not dest.exists()
    original=read_json(ROOT/'configs/training/tr12_volume_320768.json')
    frozen=read_json(source/'source-manifest.json')
    for name in ['ptcg_lab/rl_core.py','ptcg_lab/token_features.py','ptcg_lab/rl_agent.py','ptcg_lab/replay_data.py']:
        assert sha256(ROOT/name)==frozen.get(name,frozen.get(name.replace('/','\\'))),name
    shutil.copytree(source/'source'/original['bundle_path'],dest,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    shutil.copy2(ROOT/m['endpoint_model']['path'],dest/'model.pt');assert sha256(dest/'model.pt')==m['endpoint_model']['sha256']
    spec={'id':'tr12-early-stop-v15','kind':'transformer_rl','path':dest.relative_to(ROOT).as_posix(),
        'lineage':'dipam_unown_gradiant_ppo','parameters':{'_actor_seat_mode':'zero'},'model_sha256':sha256(dest/'model.pt'),
        'training_run_id':source.name,'training_config_sha256':sha256(source/'config.json'),'feature_schema':'full-inherited-blind-conditional-v3'}
    atomic_json(dest/'spec.json',spec)
    atomic_json(dest/'ppo-provenance.json',{'at':utcnow(),'training_run_id':source.name,'model_sha256':spec['model_sha256'],
        'endpoint_checkpoint':m['source_point']['checkpoint'],'actual_unique_lineage_decisions':106935,
        'new_TR12_unique_decisions':57762,'updates':15,'unoptimized_pending_decisions':6807,
        'endpoint_selected_as':'last committed update before user stopped training; no win-rate selection',
        'original_target_complete':False,'qualification':'unqualified early-stop candidate, independent evaluation pending',
        'CPU_recovery':ref(au/'metrics.json'),'GPU_zero_update_acceptance_pending':True})
    phase.update(early_stop_recovery=ref(au/'metrics.json'),last_committed_endpoint_spec=ref(dest/'spec.json'),
        actual_additional_unique_decisions=57762,actual_lineage_unique_decisions=106935,pending_unoptimized_decisions=6807,
        original_volume_goal_complete=False)
    task=s['research_stage']['engineering_tasks'][read_json(au/'config.json')['hypothesis_id']]
    task.update(status='completed',completed_at=utcnow(),result_evidence=ref(au/'metrics.json'))
    s.update(updated_at=utcnow(),status='ready',current_phase='TR12_EARLY_STOP_CPU_RECOVERY_PASSED_GPU_ACCEPTANCE_PENDING',
        next_action='Run only zero-update GPU acceptance; then frozen5650BO3 independent evaluation and analysis. No scientific continuation.')
    elapsed=time.monotonic()-start;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
    s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_EARLY_STOP_VOLUME_AND_MODEL_COMMIT','budget_hypothesis_id':'TR12','CPU_seconds':elapsed,'audit':ref(au/'metrics.json')})
    atomic_json(sp,s)
    latest=read_json(ROOT/'research/autonomy/latest-continuation.json');latest.update(at=utcnow(),current_phase=s['current_phase'],
        TR12_training_stopped_by_user=True,TR12_verified_new_actual_unique_decisions=57762,
        TR12_verified_lineage_actual_unique_decisions=106935,TR12_verified_new_PPO_updates=7,
        newest_complete_untrained_tail_decisions=6807,TR12_early_stop_recovery=ref(au/'metrics.json'),
        actual_project_unique_PPO_decisions=revised['actual_unique_training_decisions'],budget_snapshot=s['budget_used'],next_action=s['next_action'])
    atomic_json(ROOT/'research/autonomy/latest-continuation.json',latest)
    print({'CPU_recovery_passed':True,'new_TR12_decisions':57762,'project_actual_unique':revised['actual_unique_training_decisions'],
        'project_updates':revised['total_committed_PPO_updates'],'candidate':ref(dest/'spec.json'),'GPU_acceptance_pending':True})
if __name__=='__main__':main()
