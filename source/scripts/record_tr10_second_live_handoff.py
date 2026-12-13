"""Publish current continuation without editing the live runner's state."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.ppo_accounting import update_decisions

root=Path(__file__).resolve().parents[1];s=read_json(root/'research/autonomy/state.json')
rid='20261027T094058Z_tr10-original-second-actual-counter_2063d8'
if s.get('active_run_id')!=rid or not s.get('active_job') or s['active_job']['run_id']!=rid:
    raise RuntimeError('Read actual current job before publishing handoff')
def ev(path):
    path=root/path
    return dict(path=path.relative_to(root).as_posix(),sha256=sha256(path))
audit_ref=ev('runs/20261027T093455Z_tr10-cold-schema-repair_874fe1/verified-recovery-report.json')
a=read_json(root/audit_ref['path']);lease=read_json(root/'runs'/rid/'remote-job.json')
old=read_json(root/'research/autonomy/CURRENT_VOLUME.json');checked=[]
sources={f['hypothesis_id']:Path('runs')/f['canonical_training_family']/'training-updates.json' for f in old['families'][:4]}
sources['TR09']=Path('runs/20261027T043431Z_tr09-hdd2-original-second_dd63bc/remote-results/training-updates.json')
for identity,path in sources.items():
    rows=read_json(root/path)
    checked.append(dict(hypothesis_id=identity,trace=ev(path),PPO_updates=len(rows),
        legacy_consumed_decisions=sum(x['decisions'] for x in rows),
        unique_actual_PPO_trained_decisions=sum(update_decisions(x) for x in rows)))
warning=root/'research/autonomy/engineering/HISTORICAL_ACTUAL_VOLUME_AUDIT_REQUIRED_20261027.json'
atomic_json(warning,dict(at=utcnow(),legacy_ledger=ev('research/autonomy/CURRENT_VOLUME.json'),
    legacy_658538_is_consumed_not_verified_actual_unique=True,checked_metadata_traces=checked,
    remaining_checkpoint_history_audit=['TR05','TR07','TR08'],TR06_zero_updates_preserved=True,
    scientific_classifications_valid_streak_attempts_fees_stops_and_champion_unchanged=True,
    next='After current heavy job ends, run one controlled local immutable checkpoint/trace audit, preserve old ledger bytes, publish corrected actual scale without rewriting any old scientific result.'))
proof=root/'research/autonomy/engineering/TR10-original-second-live-handoff-20261027.json'
atomic_json(proof,dict(at=utcnow(),run_id=rid,exec_session_id=52933,
    original_first_full_audit=audit_ref,original_first_seconds=a['first_attempt_seconds'],
    original_second_limit_seconds=7200,original_two_attempt_cap_seconds=14400,
    actual_GPU_start_probe=lease['actual_gpu_start_probe'],identity=lease['identity'],
    inherited_counts={k:a[k] for k in ['complete_BO3','complete_games','sampled_decisions',
        'unique_PPO_trained_decisions','legacy_consumed_decisions','PPO_updates','pending_decisions']},
    new_actual_GPU_restore_and_before_optimizer_parity='pending; read actual same-job outputs',
    corrected_actual_target=32768,target_is_not_strength_or_final_release_qualification=True,
    archive_counter_compatibility=ev('research/autonomy/engineering/TR10-counter-only-writer-compatibility-20261027.json'),
    third_training_attempt_allowed=False,live_state_modified=False))
c=read_json(root/'research/autonomy/latest-continuation.json')
c.update(at=utcnow(),current_phase='TR10_DIAGNOSTIC_ORIGINAL_SECOND_ACTIVE',
    active_run_id=rid,exec_session_id=52933,active_job_identity=s['active_job'],remote_job_identity=lease,
    project_status='running',goal_status_observed='active',platform_original_goal_resume_required=False,
    budget_snapshot=s['budget_used'],TR10_original_first_full_audit=audit_ref,
    TR10_original_second_live_handoff=ev(proof.relative_to(root)),
    TR10_observed_counts={k:a[k] for k in ['complete_BO3','complete_games','sampled_decisions','unique_PPO_trained_decisions','PPO_updates']},
    TR10_actual_unique_PPO_trained_decisions=a['unique_PPO_trained_decisions'],TR10_legacy_consumed_decisions=a['legacy_consumed_decisions'],
    TR10_next_batch_observed_pending_decisions=a['pending_decisions'],
    TR10_first_training_seconds=a['first_attempt_seconds'],TR10_no_unstarted_original_attempts=True,
    historical_actual_scale_audit_required=ev(warning.relative_to(root)),
    known_limitations=['Original second running; complete actualunique32768 target not yet reached.',
        '658538 historical legacy ledger overcounts unused first-epoch KL samples; correct from immutable full update histories, do not quote it as actualunique.',
        'Historical old failures/fees/attempts/scientific classifications/stagnation remain unchanged.',
        'Future incremental hash cache and600s/1GiB archive cadence remain unaccepted and unused.',
        'No candidate promoted; independent50smoke/480screen, conditional1600confirmation and final release gates remain.'],
    next_action='Track sameexec52933; require actual fullGPU fresh-process model/optimizer/allRNG/pending logp/value restore then perbatch CPU/GPU parity. No third or fresh restart. Fullactual32768 before export and50smoke/480screen; finalpool protected. After terminal reconcile costs/fullarchive and actual unique scale with controlled local immutable audit. Never count pending/unoptimized or repeated epochs. Sole original second remains within7200 and first+second<=14400.',
    last_goal_turn_classification='progress',pending_preparation_accounting=None)
atomic_json(root/'research/autonomy/latest-continuation.json',c)
print(dict(active_run_id=rid,exec_session_id=52933,inherited_actual_unique=a['unique_PPO_trained_decisions'],
    pending=a['pending_decisions'],GPU=lease['actual_gpu_start_probe']['selected_row'][0],old_scale_not_claimed_as_actual=True,live_state_modified=False))
