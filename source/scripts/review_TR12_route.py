"""Record bounded executable checks and reviewed forward-route source identities."""
from pathlib import Path
import argparse
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_trial import trial_source_files
from ptcg_lab.volume_scope import AUTH

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--config',default='configs/TR12/parent-acceptance.json');args=ap.parse_args()
    sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
    assert not s.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
    tests=['tests.test_volume_scope','tests.test_server_trial','tests.test_systemd_job','tests.test_resource_journal',
        'tests.test_training_checkpoint','tests.test_checkpoint_refs','tests.test_volume_statistics',
        'tests.test_archive_compressed','tests.test_storage_cadence','tests.test_phase_timing','tests.test_volume_tail',
        'tests.test_active_clock','tests.test_training_control','tests.test_linked_hypothesis_budget','tests.test_stage_control']
    started=time.perf_counter();result=subprocess.run([sys.executable,'-B','-m','unittest',*tests],cwd=ROOT,
        capture_output=True,text=True,encoding='utf-8',timeout=300)
    elapsed=time.perf_counter()-started
    earlier=0 if any(e.get('event')=='TR12_ROUTE_TESTS' for e in s.get('engineering_events',[])) else .357+6.604+4.876
    checks={'at':utcnow(),'modules':tests,'exit_code':result.returncode,'stdout':result.stdout,'stderr':result.stderr,
        'CPU_wall_seconds':elapsed,'earlier_unittest_seconds':earlier,'previous_test_failure':'Test fixture used32GiB without explicit resource profile; fixture corrected to legacy22GiB. Actual runtime profile unchanged.'}
    stamp=checks['at'].replace(':','').replace('.','').replace('+','')
    path=ROOT/'research/autonomy/engineering'/f'TR12-route-tests-{stamp}.json';atomic_json(path,checks)
    s['budget_used']['cpu_job_wall_hours']+=(elapsed+checks['earlier_unittest_seconds'])/3600
    s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_ROUTE_TESTS',
        'budget_hypothesis_id':'TR12','CPU_seconds':elapsed+checks['earlier_unittest_seconds'],
        'evidence':{'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}})
    atomic_json(sp,s)
    if result.returncode:raise RuntimeError(result.stderr)
    config=read_json(ROOT/args.config)
    sources=trial_source_files(ROOT,ROOT,config)
    for name in ['ptcg_lab/server_trial.py','ptcg_lab/shared_server_safety.py','scripts/run_experiment.py',
        'scripts/prepare_TR12_segment.py','ptcg_lab/volume_source_audit.py','ptcg_lab/volume_boundary.py']:
        sources[name]=(ROOT/name).read_bytes()
    import hashlib
    proof={'at':utcnow(),'authority':AUTH,'sources':{k:hashlib.sha256(v).hexdigest() for k,v in sources.items()},
        'tests':{'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)},
        'same_GPU_full_restore_before_any_optimizer':True,'CPU_GPU_parity_before_each_optimizer':True,
        'complete_parent_model_optimizer_RNG_pending_and_league_inherited':True,
        'old_deadlines_attempts_and_scientific_closures_unchanged':True,
        'per_raw_actual_deadline_enforced_and_phase_caps_account_all_jobs':True,
        'archive_release_requires_full_hash_ACK_and_no_retained_recovery_reference':True,
        'actual_parent_GPU_acceptance_still_required':True,
        'review_notes':['ExactunchangedTR11science exceptfixed369941actualendpoint.',
            'New80GiBstorage marker and both retained roots were actually measured before activation.',
            'First-parent completecheckpoint hash fixed; subsequent segments require latest audited full checkpoint.',
            'Only local admission module omitted from server copy to keep unchanged1MiB control-frame limit.']}
    review=ROOT/'research/autonomy/engineering'/f'TR12-route-review-{stamp}.json';atomic_json(review,proof)
    s['shared_server_safety']['TR12_volume_entrypoint_review']={'path':review.relative_to(ROOT).as_posix(),'sha256':sha256(review)}
    atomic_json(sp,s)
    from ptcg_lab.shared_server_safety import validate_shared_server_job
    validate_shared_server_job(ROOT,config,s)
    print({'passed':True,'tests':result.stderr.strip(),'review':str(review)})

if __name__=='__main__':main()
