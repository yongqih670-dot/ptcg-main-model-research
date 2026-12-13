from pathlib import Path
import datetime,hashlib,json,shutil,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr15_scope import AUTH,validate_stage
from ptcg_lab.tr15_acceptance_reuse import validate_local
D=R/'research/autonomy/activations/TR15-selfplay-100000-20261101';F=D/'recovery-20261102'
s=read_json(R/'research/autonomy/state.json');phase=s['forward_phases']['TR15']
assert not s.get('active_job') and not s.get('active_run_id') and not (D/'executor.lock').exists()
validate_local(R,phase['acceptance_reuse'])
assert len(phase['engineering_run_ids'])==7 and len(phase['training_run_ids'])==1
assert read_json(F/'SCIENCE_INIT_RECONCILED.json')['service_never_created']
before=F/'before-storage-repair';before.mkdir()
for p in [R/'research/autonomy/state.json',D/'executor-source-manifest.json',D/'executor-CPU-accounting.json',D/'executor-progress.json']:
 q=before/p.name;shutil.copyfile(p,q)
plan=read_json(F/'STORAGE_GAP_PLAN.json');shutil.copyfile(F/'STORAGE_GAP_PLAN.json',F/'STORAGE_GAP_INVENTORY.json')
selected=[];logical=0
for row in sorted(plan['rows'],key=lambda x:x['bytes']*len(x['aliases']),reverse=True):
 selected.append(row);logical+=row['bytes']*len(row['aliases'])
 if logical>=512*2**20:break
assert selected and logical>=512*2**20 and len(selected)<=64
plan.update(rows=selected,candidate_original_bytes=sum(r['bytes'] for r in selected),candidate_logical_bytes=logical,
            selection='Smallest descending-size prefix providing512MiB logical headroom; complete original inventory retained.')
atomic_json(F/'STORAGE_GAP_PLAN.json',plan)
old=read_json(D/'configs/tr15-closed-server-trajectory-gzip-256.json')
cfg=dict(old,server_trajectory_plan={'path':(F/'STORAGE_GAP_PLAN.json').relative_to(R).as_posix(),'sha256':sha256(F/'STORAGE_GAP_PLAN.json')},
    retirement_module_sha256=sha256(R/'ptcg_lab/tr15_server_archive.py'),
    primary_change='Release only the small measured storage-reservation gap with accepted complete-hash/ACK lossless archival; no model or recovery deletion.',
    success_criteria='Complete original/encoded/decompressed SHA256 and durable ACK; all44 current recovery indices and protected models unchanged; enough actual headroom for the unchanged16GiB science forecast plus384MiB guard/initialization margin.')
atomic_json(F/'storage-gap-configuration.json',cfg)
def ref(p):return {'path':p.relative_to(R).as_posix(),'sha256':sha256(p)}
# Apply the already recorded small duplicate CPU corrections at this idle boundary.
pending=F/'ADDITIONAL_CPU_CORRECTIONS_PENDING.json';correction=read_json(pending)
assert correction['status']=='pending_idle_application'
for row in correction['rows']:
 assert sha256(R/row['unchanged_original_receipt']['path'])==row['unchanged_original_receipt']['sha256']
shutil.copyfile(pending,before/pending.name)
s['budget_used']['cpu_job_wall_hours']+=correction['CPU_seconds_delta']/3600
correction.update(status='applied',applied_at=utcnow());atomic_json(pending,correction)
phase['additional_CPU_corrections']=ref(pending)
start=datetime.datetime.fromisoformat(read_json(before/'executor-CPU-accounting.json')['at'])
seconds=max(0,(datetime.datetime.now(datetime.timezone.utc)-start).total_seconds())
record=F/'STORAGE_REPAIR_PREPARATION_CPU.json';assert not record.exists()
atomic_json(record,{'at':utcnow(),'CPU_seconds':seconds,'charged_once':True,'interval_start':start.isoformat(),
 'method':'idle post-acceptance capacity diagnosis, inventory and continuation preparation; no controlled job overlapped'})
s['budget_used']['cpu_job_wall_hours']+=seconds/3600
phase.update(storage_gap_repair_configuration=ref(F/'storage-gap-configuration.json'),storage_gap_repair_preparation_CPU=ref(record),
             scientific_training_started=False,failed_zero_service_science_run=phase['training_run_ids'][0])
s.update(updated_at=utcnow(),current_phase='TR15_storage_reservation_gap_repair',
         next_action='Last bounded lossless archive, then the remaining scientific raw from pristine TR14v41; full native evidence reused unchanged.')
atomic_json(R/'research/autonomy/state.json',s)
sources=read_json(before/'executor-source-manifest.json')
sources.update(at=utcnow(),post_acceptance_only=True)
sources['files']={name:sha256(R/name) for name in sources['files']}
for p in [R/'scripts/TR15_post_acceptance.py',R/'scripts/TR15_post_acceptance_entry.py',R/'scripts/launch_TR15_post_acceptance.py',
          F/'storage-gap-configuration.json',F/'STORAGE_GAP_PLAN.json']:
 sources['files'][p.relative_to(R).as_posix()]=sha256(p)
atomic_json(D/'executor-source-manifest.json',sources)
validate_local(R,phase['acceptance_reuse'])
atomic_json(F/'STORAGE_REPAIR_READY.json',{'at':utcnow(),'files':len(selected),'original_GiB':plan['candidate_original_bytes']/2**30,
    'logical_GiB':logical/2**30,'last_engineering_raw_used_prospectively':True,'one_scientific_raw_remaining':True,
    'native_code_environment_model_format_unchanged':True,'CPU_duplicate_correction_applied_seconds':correction['CPU_seconds_delta'],
    'preparation_CPU_seconds_charged':seconds,'original_attempts_and_fees_preserved':True})
print(read_json(F/'STORAGE_REPAIR_READY.json'))
