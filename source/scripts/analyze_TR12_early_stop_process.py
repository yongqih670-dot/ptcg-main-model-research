"""Read retained evidence, report training health/cost without new computation."""
import json,math,statistics,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.ppo_accounting import update_decisions

def main():
    started=time.monotonic();s=read_json(ROOT/'research/autonomy/state.json');phase=s['forward_phases']['TR12']
    ref=phase['early_stop_recovery'];assert sha256(ROOT/ref['path'])==ref['sha256'];audit=read_json(ROOT/ref['path'])
    run=ROOT/'runs'/audit['source_run_id'];updates=read_json(run/'remote-results/training-updates.json')[8:]
    health=[]
    for u in updates:
        successful=[x for x in u['steps'] if not x['skipped_for_kl']];total=sum(x['batch'] for x in successful)
        fields=['loss','policy_loss','value_loss','entropy','approx_kl','clip_fraction','grad_norm']
        means={k:sum(x[k]*x['batch'] for x in successful)/total for k in fields}
        ranges={k:[min(x[k] for x in successful),max(x[k] for x in successful)] for k in fields}
        assert all(math.isfinite(v) for v in means.values())
        health.append({'version':u['version'],'consumed_rollout_decisions':u['decisions'],
            'unique_successful_first_epoch_decisions':update_decisions(u),'unique_coverage_fraction':update_decisions(u)/u['decisions'],
            'successful_minibatches':len(successful),'optimizer_examples_with_repeated_epochs_NOT_unique':total,
            'KL_skipped_minibatches':sum(x['skipped_for_kl'] for x in u['steps']),
            'KL_skip_evidence':[x for x in u['steps'] if x['skipped_for_kl']],
            'weighted_successful_minibatch_means':means,'successful_minibatch_ranges':ranges,
            'first_policy_gradient_l2':successful[0].get('policy_gradient_l2'),
            'first_weighted_value_shared_gradient_l2':successful[0].get('weighted_value_shared_gradient_l2'),
            'grad_norm_is_before_configured_0_5_clipping':True})
    train=read_json(run/'remote-results/phase-timing-train.json');control=read_json(run/'phase-timing-controller.json')
    for timer in [train,control]:assert abs(timer['wall_seconds']-sum(timer['exclusive_seconds'].values()))<.001
    attempts=read_json(run/'attempts.json');a=attempts[0];wall=a['seconds'];net=a.get('counted_execution_seconds',wall)
    terminal=read_json(run/'remote-terminal.json');props=terminal['service_properties']
    remote_lifetime=(int(props['ExecMainExitTimestampMonotonic'])-int(props['ExecMainStartTimestampMonotonic']))/1e6
    per_phase={k:{'seconds':v,'percent_of_instrumented_training_process':100*v/train['wall_seconds']} for k,v in sorted(train['exclusive_seconds'].items(),key=lambda x:-x[1])}
    report={'at':utcnow(),'source_run_id':run.name,'CPU_full_recovery_evidence':ref,
        'training_stopped_by_user':True,'original_additional_target':320768,'actual_TR12_new_unique_decisions':57762,
        'original_target_completion_fraction':57762/320768,'original_target_shortfall':320768-57762,
        'parent_unique_not_counted_again':49173,'lineage_actual_unique':106935,'TR12_PPO_updates':7,
        'new_complete_BO3':366,'new_complete_games':944,'new_sampled_decisions':64622,
        'new_rollout_decisions_consumed':sum(u['decisions'] for u in updates),'unoptimized_tail':6807,
        'consumed_but_not_successful_first_epoch_covered':sum(u['decisions']-update_decisions(u) for u in updates),
        'segment002_new_unique_decisions':33035,'segment002_new_complete_BO3':224,'segment002_new_complete_games':583,
        'segment002_new_sampled_decisions_excluding_carried104':39791,'carried_pending_from_segment001':104,
        'interrupted_BO3_472_preserved_excluded':True,'pending_series_660_through696_preserved_not_optimized':True,
        'per_update_training_health':health,'policy_gradient_health_passed':audit['policy_gradient_health_passed'],
        'training_health_interpretation':[
            'Finite model/optimizer and nonzero policy gradients prove updates executed, not improved playing strength.',
            'Loss/entropy/KL and gradient means are conditional on different on-policy batches and cannot establish a learning curve in win rate.',
            'Version15 consumed8245 but its last53 first-epoch examples were stopped for KL; only8192 count.',
            'All6807 pending decisions remain unoptimized; copied states, additional epochs and recovery probes add no unique volume.'
        ],
        'segment002_cost':{'original_attempt':attempts,'charged_execution_seconds':net,'verified_shared_wait_seconds':a.get('verified_shared_wait_seconds',0),
            'raw_wall_seconds':wall,'GPU_job_hours':net/3600,'remote_service_monotonic_seconds':remote_lifetime,
            'training_instrumented_seconds':train['wall_seconds'],'local_controller_instrumented_seconds':control['wall_seconds'],
            'unique_decisions_per_charged_second':33035/net,'charged_seconds_per10000_unique':10000*net/33035,
            'failed_local_status_preserved':True,'preparation_restore_archival_unknown_and_IO_wait_counted':True},
        'training_process_exclusive_phases':per_phase,'training_inclusive_phases_NONADDITIVE':train['inclusive_seconds_nonadditive'],
        'controller_exclusive_seconds_NONADDITIVE_WITH_TRAIN':control['exclusive_seconds'],
        'timing_limits':['Only exclusive spans within one process add to its wall; train/controller overlap and cannot be summed.',
            'PPO timing is host elapsed, not CUDA kernel execution or GPU utilization.',
            'Archive receive/compress/verify combines transport, local compression and hashes; no independent network-causality measurement.',
            'Shared-resource gate overhead and storage/ACK pacing are not verified shared-resource idle time; credited wait remains0.',
            'The first segment retains its conservative full8h charge; it must not be replaced with this segment throughput.'],
        'stop_root_cause':{'proven_server_stop':'checkpointed_archive_backpressure at version15 with542972266 pending bytes/79 objects, above512MiB bound',
            'proven_local_failure':'trial_outcome recognized a narrower set of checkpointed phases and rejected checkpointed_archive_backpressure despite exact clean server terminal identity',
            'data_loss_observed':False,'backlog_eventual_archive_ACK_count':477,
            'underlying_slowdown_evidence':'Checkpoint full hashes, storage admission/pacing and archive ACK waits are measured; transport internals are not isolated.',
            'network_bottleneck_proven':False,'concurrent_GitHub_upload_causal_effect_proven':False,
            'no_training_route_optimization_or_training_restart_performed':True},
        'resource_peak':{'service_memory_bytes':read_json(run/'remote-results/trial-metrics.json')['cgroup_memory_peak_bytes'],
            'own_GPU_memory_MiB':read_json(run/'remote-results/trial-metrics.json')['own_service_gpu_memory_peak_mib'],
            'GPU_peak_allocated_bytes':read_json(run/'remote-results/progress.json')['cuda_peak_allocated_bytes'],
            'GPU_peak_reserved_bytes':read_json(run/'remote-results/progress.json')['cuda_peak_reserved_bytes']},
        'independent_strength_conclusion':'pending frozen5650BO3 independent evaluation; training health and recovery do not establish strength gain',
        'scientific_training_restarted':False,'full_dataset_GitHub_upload_restarted':False,
        'analysis_CPU_seconds':time.monotonic()-started}
    out=ROOT/'research/autonomy/TR12-process-analysis.json';assert not out.exists();atomic_json(out,report)
    print(json.dumps({'report':str(out),'new_unique':57762,'fraction':report['original_target_completion_fraction'],
        'seconds_per10000':report['segment002_cost']['charged_seconds_per10000_unique'],
        'per_update_health':health,'analysis_CPU_seconds':report['analysis_CPU_seconds']},ensure_ascii=True))
if __name__=='__main__':main()
