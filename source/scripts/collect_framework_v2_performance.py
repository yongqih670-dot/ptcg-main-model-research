"""Collect one actual terminal case and preserve truthful archive/cost evidence."""
from pathlib import Path
import argparse,copy,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_ack import archive_root,validate_ack
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.systemd_job import terminal,identity as service_identity
OUT=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
p=argparse.ArgumentParser();p.add_argument('--run',required=True);a=p.parse_args()
run=(ROOT/'runs'/a.run).resolve();assert run.parent==ROOT/'runs'
state=read_json(ROOT/'research/autonomy/state.json');registry=state['engineering_scopes']['framework_efficiency_v2']
assert state['active_job'] is None and state['active_run_id'] is None and state['status']=='stopped_by_user'
assert a.run in registry['run_ids']
attempts=read_json(run/'attempts.json');attempt=attempts[-1];m=read_json(run/'metrics.json')
assert attempt['exit_code']==0 and attempt['status']=='completed' and m['framework_v2_fixed_replay_accepted']
t=read_json(run/'remote-terminal.json');props=t['service_properties']
assert terminal(props) and service_identity(props,t['host_boot_id'])==t['identity']
assert props['Result']=='success' and props['ExecMainStatus']=='0' and not props['ControlGroup']
c=read_json(run/'config.json');spec=c['framework_v2_acceptance'];case=f"{spec['case']}-{spec['repeat']}"
assert case==registry['current_performance_case']
warm=read_json(run/'remote-results/framework-v2-performance-warm.json');cold=read_json(run/'remote-results/framework-v2-performance-cold.json')
assert warm['complete'] and warm['full_state_exact_restore'] and cold['passed'] and cold['two_complete_points']
assert warm['complete_BO3']==48 and warm['rollout_decisions']==8203 and warm['successful_first_epoch_decisions']==8203
assert cold['logp_max_abs']<=1e-4 and cold['value_max_abs']<=2e-4
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
folder=archive_root(run/'online-archive');acks=[]
for path in sorted((folder/run.name/'acks').glob('*.json')):
    ack=read_json(path);validate_ack(ack,run.name,t['lease_epoch'],ack['object'],ack['sha256'],ack['bytes'],ack['sequence'])
    saved=folder/ack['archive_relative'];assert saved.is_file() and saved.stat().st_size==ack['storage']['bytes']
    assert ack['storage']['codec']=='gzip'
    acks.append(ack)
assert acks,'Real network archive produced no durable ACKs'
index=warm['recovery_index_full_network_ACK']['actual_outer_transfer_ACK']
assert any(x==index for x in acks)
verify_archive(folder,index)  # only the small final index; all raw objects were verified by the receiver
case_acks=[x for x in acks if x['object'].startswith('framework-v2-objects/'+case+'/')]
assert case_acks
cache=read_json(run/'unchanged-archive-cache-prepared.json');assert cache['before_service_start'] and cache['new_ACKs_created']==0
cache_hashes={r['sha256'] for r in cache['published_gzip_aliases'] if r['role']==case}
cached_acks=[r for r in case_acks if r['sha256'] in cache_hashes]
new_acks=[r for r in case_acks if r['sha256'] not in cache_hashes]
cpu_archive=run/'remote-results/framework-v2-prior-CPU-archive.json'
if cpu_archive.exists():
    prior=read_json(cpu_archive);assert prior['complete']
    expected={(x['sha256'],x['bytes']) for x in prior['source_files']}
    actual={(x['sha256'],x['bytes']) for x in acks if x['object'].startswith('framework-v2-objects/cpu-recovery/')}
    assert expected<=actual
    atomic_json(OUT/'CPU-full-archive-accepted.json',dict(at=utcnow(),complete=True,
        CPU_difference=ref(OUT/'CPU-acceptance.json'),transfer_run_id=run.name,
        complete_raw_source_objects=len(prior['source_files']),complete_raw_bytes=sum(x['bytes'] for x in prior['source_files']),
        all_original_raw_SHA256_verified_by_durable_receiver=True,compressed_SHA256_evidence_retained=True,
        two_recovery_points_and_original_references_covered=True,
        server_cold_restore_reused=ref(ROOT/'runs/20261029T142555Z_framework-v2-checkpoint-difference_fdf744/remote-results/framework-v2-fresh-result.json'),
        local_new_archive_cold_restore_reexecuted=False,originals_deleted=0,
        transfer_evidence=ref(cpu_archive)))
record=dict(at=utcnow(),status='accepted_engineering_case_not_scientific_result',case=case,run_id=run.name,
    actual_exit_code=0,actual_CPU_job_seconds=attempt['seconds'],actual_GPU_job_seconds=0,
    same_input_ready_worker_plus_cold_seconds=m['same_input_ready_worker_plus_cold_seconds'],
    actual_warm_subprocess_seconds=m['actual_warm_subprocess_seconds'],actual_cold_subprocess_seconds=m['actual_cold_subprocess_seconds'],
    shared_prior_CPU_archive_seconds=m['shared_prior_CPU_archive_seconds'],
    complete_BO3=48,successful_first_epoch_decisions=8203,scientific_decision_credit=0,
    final_model_optimizer_digest=m['final_model_optimizer_digest'],final_RNG_digest=m['final_RNG_digest'],
    full_state_exact_restore=True,two_cold_points_exact=True,logp_max_abs=cold['logp_max_abs'],value_max_abs=cold['value_max_abs'],
    maximum_reliable_commit_gap_seconds=warm['maximum_reliable_commit_gap_seconds'],
    measured_gap_at_most600=warm['maximum_reliable_commit_gap_seconds']<=600,
    phases_seconds=warm['phases_seconds'],overlapping_component_times_cannot_be_summed=True,
    immutable_object_and_capacity_counters={k:warm.get(k) for k in ['objects','hash_evidence_bytes_read','hash_evidence_cache_hits','capacity_full_scans','controlled_read_bytes']},
    actual_network_transport=warm['transport'],durable_unique_case_archive_ACKs=len(case_acks),
    cache_policy='same frozen unchanged-input pool; new update outputs never prepopulated',
    reused_unchanged_case_archive_ACKs=len(cached_acks),reused_unchanged_original_raw_bytes=sum(r['bytes'] for r in cached_acks),
    newly_downloaded_unique_output_ACKs=len(new_acks),newly_downloaded_original_raw_bytes=sum(r['bytes'] for r in new_acks),
    byte_counts_are_original_raw_coverage_not_ZLIB_wire_bytes=True,
    case_archive_raw_bytes=sum(x['bytes'] for x in case_acks),case_archive_compressed_bytes=sum(x['storage']['bytes'] for x in case_acks),
    all_archive_original_raw_SHA256_verified_by_receiver=True,originals_deleted=0,
    peak_service_memory_bytes=int(props['MemoryPeak']),project_growth_bytes=m.get('project_growth_bytes'),
    source_manifest=ref(run/'source-manifest.json'),remote_source=ref(run/'remote-source.json'),config=ref(run/'config.json'),
    remote_manifest=ref(run/'remote-training-manifest.json'),terminal=ref(run/'remote-terminal.json'),
    metrics=ref(run/'metrics.json'),warm_report=ref(run/'remote-results/framework-v2-performance-warm.json'),
    cold_report=ref(run/'remote-results/framework-v2-performance-cold.json'),
    GPU_AMP_native_environment_stepping_accepted=False,formal_training_route_enabled=False)
from ptcg_lab.framework_v2_checkpoint_cadence import assess_runtime_gap
record['reliable_commit_gap_assessment']=assess_runtime_gap(c,warm['maximum_reliable_commit_gap_seconds'])
# measured_gap_at_most600 above remains an exact historical 600-second predicate.
directory=OUT/'accepted-cases';directory.mkdir(exist_ok=True)
completed=registry.setdefault('completed_performance_cases',[])
if completed:
    prior=read_json(directory/(completed[0]+'.json'))
    assert record['final_model_optimizer_digest']==prior['final_model_optimizer_digest'],'Same-input final model/optimizer parity failed'
    assert record['final_RNG_digest']==prior['final_RNG_digest'],'Same-input all RNG parity failed'
assert case not in completed
atomic_json(directory/(case+'.json'),record);completed.append(case)
registry['new_object_archive_pending']=not (OUT/'CPU-full-archive-accepted.json').exists()
registry['last_performance_result']=ref(directory/(case+'.json'))
state['updated_at']=utcnow();state['next_action']='Collect frozen framework v2 CPU replay cases in declared order; no science or TR12/LM02 continuation.'
atomic_json(ROOT/'research/autonomy/state.json',state)
latest=read_json(ROOT/'research/autonomy/latest-continuation.json');latest.update(at=utcnow(),budget_snapshot=copy.deepcopy(state['budget_used']),next_action=state['next_action'])
latest['independent_framework_v2_engineering'].update(status='performance_case_collected',completed_cases=completed,
    last_performance_result=ref(directory/(case+'.json')),last_run_id=run.name)
atomic_json(ROOT/'research/autonomy/latest-continuation.json',latest)
print({k:record[k] for k in ['case','actual_CPU_job_seconds','same_input_ready_worker_plus_cold_seconds',
    'durable_unique_case_archive_ACKs','maximum_reliable_commit_gap_seconds','logp_max_abs','value_max_abs']})
