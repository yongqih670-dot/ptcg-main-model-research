"""Close the actual CPU difference job without claiming archive/performance."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
OUT=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
run=ROOT/'runs/20261029T142555Z_framework-v2-checkpoint-difference_fdf744'
s=read_json(ROOT/'research/autonomy/state.json');assert s['active_job'] is None
a=read_json(run/'attempts.json');t=read_json(run/'remote-terminal.json');m=read_json(run/'metrics.json')
assert a[-1]['status']=='completed' and a[-1]['exit_code']==0 and m['framework_v2_checkpoint_accepted']
assert t['service_properties']['ExecMainStatus']=='0' and not t['service_properties']['ControlGroup']
warm=read_json(run/'remote-results/framework-v2-result.json');cold=read_json(run/'remote-results/framework-v2-fresh-result.json')
for d in [warm,cold]:
    assert d['complete'] and d['full_state_exact'] and d['two_points_restored']
    assert d['pending_decisions']==104 and d['league_snapshots']==12 and d['reference_count']==16
    assert d['optimizer_steps']==0 and d['scientific_decisions']==0
assert cold['fresh_process']
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
proof=dict(at=utcnow(),status='CPU_difference_passed_new_object_archive_pending',run_id=run.name,
    actual_exit_code=0,actual_cpu_job_seconds=a[-1]['seconds'],actual_GPU_job_seconds=0,
    warm_seconds=warm['seconds'],cold_seconds=cold['seconds'],two_retained_generations=[1,2],
    full_state_exact=True,independent_fresh_process=True,pending_decisions=104,league_snapshots=12,
    reference_count=16,canonical_references_full_hash_verified=True,optimizer_steps=0,scientific_decisions=0,
    cgroup_empty=True,peak_memory_bytes=int(t['service_properties']['MemoryPeak']),
    source_original_archives_reused=True,new_v2_object_local_archive_complete=False,
    new_v2_objects_retained_server=True,old_or_new_originals_deleted=0,
    formal_training_route_enabled=False,server_speedup_measured=False,
    terminal=ref(run/'remote-terminal.json'),warm=ref(run/'remote-results/framework-v2-result.json'),
    cold=ref(run/'remote-results/framework-v2-fresh-result.json'),metrics=ref(run/'metrics.json'),
    observation_connection_failure={'message':'Connection closed by192.0.2.1 port22022',
        'scope':'one independent read-only observation; original job completed normally',
        'job_restarted':False},
    next_action='Archive the new v2 recovery objects and execute same-input CPU performance cases through new bound tickets.')
atomic_json(OUT/'CPU-acceptance.json',proof)
s['engineering_scopes']['framework_efficiency_v2'].update(CPU_checkpoint_difference=ref(OUT/'CPU-acceptance.json'),
    CPU_difference_passed=True,new_object_archive_pending=True)
s['next_action']=proof['next_action']+' TR12 and LM02 remain ended.';s['updated_at']=utcnow()
atomic_json(ROOT/'research/autonomy/state.json',s)
latest=read_json(ROOT/'research/autonomy/latest-continuation.json')
latest.update(at=utcnow(),active_run_id=None,next_action=s['next_action'])
latest['independent_framework_v2_engineering'].update(status='CPU_difference_passed_archive_and_performance_pending',
    CPU_acceptance=ref(OUT/'CPU-acceptance.json'),last_run_id=run.name)
atomic_json(ROOT/'research/autonomy/latest-continuation.json',latest)
print({'actual_CPU_job_seconds':a[-1]['seconds'],'warm_seconds':warm['seconds'],'cold_seconds':cold['seconds'],
    'new_object_archive_pending':True,'TR12_stopped':s['status']=='stopped_by_user'})
