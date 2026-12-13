"""Freeze same-byte archive consolidation batches within original CPU budget."""
from pathlib import Path
import copy,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
def main():
    began=time.monotonic();sp=ROOT/'research/autonomy/state.json';s=read_json(sp);ph=s['forward_phases']['PB1']
    if s.get('active_job') or s.get('active_run_id'):raise ValueError('Idle sole controller only')
    folder=ROOT/'research/autonomy/activations/PB1-public-replay-20261109/immutable-input-physical-dedup-20261110'
    ip=folder/'READONLY_INVENTORY_005.json';inv=read_json(ip)
    if not inv['complete'] or not inv['no_running_owned_project_services']:raise ValueError('Actual closed-snapshot read-only evidence required')
    tests=subprocess.run([sys.executable,'-B','-m','unittest','tests.test_pb1_immutable_hardlink','-v'],cwd=ROOT,text=True,capture_output=True)
    log=folder/'CPU_HARDLINK_REGRESSIONS.log'
    if log.exists():raise FileExistsError('Immutable tests')
    log.write_text(tests.stdout+tests.stderr,encoding='utf-8')
    if tests.returncode:raise ValueError('Same-byte preservation, unknown-alias and rollback tests must pass')
    groups=[copy.deepcopy(g) for g in inv['groups'] if g['bytes']>=2**20 and g['physical_reclaim_upper_bound_bytes']>0]
    for g in groups:g['planned_full_hash_work_bytes']=g['bytes_to_independently_full_hash']+g['bytes']
    groups.sort(key=lambda g:g['planned_full_hash_work_bytes'],reverse=True)
    bins=[];limit=5*2**30
    for g in groups:
        if g['planned_full_hash_work_bytes']>limit:raise ValueError('One immutable group cannot fit a finite CPU archive batch')
        found=next((b for b in bins if b['planned_full_hash_work_bytes']+g['planned_full_hash_work_bytes']<=limit),None)
        if found is None:
            found={'groups':[],'planned_full_hash_work_bytes':0,'physical_reclaim_upper_bound_bytes':0};bins.append(found)
        found['groups'].append(g);found['planned_full_hash_work_bytes']+=g['planned_full_hash_work_bytes']
        found['physical_reclaim_upper_bound_bytes']+=g['physical_reclaim_upper_bound_bytes']
    forecast=read_json(ROOT/'research/autonomy/activations/PB1-public-replay-20261109/MAIN_ROUTE_MEASURED_FORECAST_002.json')
    remaining=(ph['CPU_hours_max']-s['budget_used']['cpu_job_wall_hours']+ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
    if len(bins)*1500+forecast['planned_CPU_seconds_with_margin']>remaining:raise ValueError('Keep full future CPU route and original final reserves protected')
    out=folder/'FROZEN_SAME_BYTE_CONSOLIDATION_PLAN.json'
    if out.exists():raise FileExistsError('Immutable archive maintenance plan')
    plan={'at':utcnow(),'scope':'Bounded archive preparation for the original failed-zero main BC capacity denial; no training or runtime/codec change',
        'inventory':ref(ip),'helper':ref(ROOT/'scripts/pb1_immutable_hardlink.py'),'CPU_tests':ref(log),'tests_passed':4,
        'original_source_run_id':'20261110T072338Z_pb1-main-bc-science-001_128771',
        'per_batch_CPU_wall_limit_seconds':1500,'hash_read_bytes_per_second':4*2**20,
        'all_original_paths_full_bytes_UID_GID_modes_and_recovery_references_preserved':True,
        'only_identical_closed_immutable_file_inodes_shared':True,'original_timestamps_and_inodes_logged_metadata_may_change':True,
        'no_old_archive_deleted_no_encoding_changed':True,'rollback_original_target_inode_link_held_until_postflight':True,
        'no_new_research_or_engineering_raw':True,'no_GPU_model_optimizer_RNG_or_native_calls':True,
        'minimum_physical_free_bytes':20*2**30,'temporary_metadata_free_headroom_bytes':16*2**20,
        'maximum_temporary_logical_backup_growth_bytes':2*2**30,
        'protected_current_runtime':ph['current_runtime_candidate'],'all_effective_caps_unchanged':ph['raw_limits'],
        'future_full_route_training_raw_deficit_not_authorized_by_maintenance':1,
        'bins':bins,'total_physical_reclaim_upper_bound_bytes':sum(b['physical_reclaim_upper_bound_bytes'] for b in bins),
        'total_full_hash_work_bytes':sum(b['planned_full_hash_work_bytes'] for b in bins)}
    atomic_json(out,plan);cost=time.monotonic()-began+5;fee=folder/'PLAN_PREPARATION_CPU.json'
    atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'new_raw':0,'basis':'Measured plan and four filesystem regressions plus5s preparation/sealing allowance'})
    s['budget_used']['cpu_job_wall_hours']+=cost/3600;ph['CPU_seconds_charged']=(s['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
    ph['support_CPU_receipts'].append(ref(fee));ph['same_byte_archive_maintenance_plan']=ref(out);s.update(updated_at=utcnow(),last_completed_action='Same-byte closed archive consolidation plan and rollback tests prepared; no server mutation yet')
    atomic_json(sp,s);print({'plan':ref(out),'batches':len(bins),'reclaim_GiB':plan['total_physical_reclaim_upper_bound_bytes']/2**30,
        'full_hash_work_GiB':plan['total_full_hash_work_bytes']/2**30,'worst_CPU_hours':len(bins)*1500/3600,
        'remaining_CPU_hours_after_this_and_full_future_route':(remaining-len(bins)*1500-forecast['planned_CPU_seconds_with_margin'])/3600})
if __name__=='__main__':main()
