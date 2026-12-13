"""Register a bounded full-state/source/storage audit for the next TR12 segment."""
import argparse
from pathlib import Path
import sys
import time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.volume_scope import AUTH,AUTH_PATH,PARENT
from ptcg_lab.storage_profile import NEW,OLD,PROJECT,validate


def main():
    start=time.perf_counter()
    p=argparse.ArgumentParser();p.add_argument('--source',required=True);a=p.parse_args()
    sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
    assert not s.get('active_job') and not s.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
    validate_no_unreconciled_remote(ROOT,s)
    phase=s['forward_phases']['TR12'];assert phase['status'] in ('preparing','active')
    expected=phase['training_run_ids'][-1] if phase['training_run_ids'] else PARENT
    assert a.source==expected
    source=ROOT/'runs'/a.source;assert source.resolve().parent==ROOT/'runs'
    base=read_json(ROOT/'configs/tr11-authorized-attempt2.json')
    authority=read_json(ROOT/AUTH_PATH)
    profile={'schema':'ptcg_HDD2_TR12_storage_v2','project_id':PROJECT,'root':NEW,'hard_max_bytes':80*2**30,
        'warning_bytes':64*2**30,'free_reserve_bytes':20*2**30,'retained_roots':[OLD],
        'authority':authority,'authority_file_sha256':AUTH['sha256'],'authority_canonical_sha256':canonical_hash(authority)}
    validate(profile,NEW)
    tasks=s['research_stage']['engineering_tasks']
    existing=[k for k in tasks if k.startswith('TR12_SOURCE_AUDIT_')]
    index=len(existing)+1;identity=f'TR12_SOURCE_AUDIT_{index:03d}'
    for key in existing:
        for rid in tasks[key]['run_ids']:
            c=read_json(ROOT/'runs'/rid/'config.json')
            if c.get('source_run_id')==a.source:
                m=ROOT/'runs'/rid/'metrics.json'
                if m.exists() and read_json(m).get('complete'):
                    print({'reuse_complete_audit':rid,'source':a.source});return
                raise RuntimeError('Prior audit of this source needs explicit same-failure root-cause reconciliation before another registration')
    cfg={k:base[k] for k in ['project_path','project_id','host','port','user','identity_file','server_project_root']}
    cfg.update(job_kind='compact_audit',audit_variant='volume_source_audit',hypothesis_id=identity,
        budget_hypothesis_id='TR12',forward_phase='TR12',TR12_authorization=AUTH,workers=1,maximum_attempts=1,
        engineering_only=True,no_training_updates=True,model_selection_forbidden=True,source_run_id=a.source,
        storage_profile=profile,previous_storage_profile=base['storage_profile'],
        recovery_fixture_source=base['numeric_reference'],origin_actor_sha256='959b220daf6777f45ad5d6aa14c35d3274bf3958ed502c7551679453e5f4aaea',
        archive_source_run_ids=[PARENT,*phase['training_run_ids'],*[rid for rid in phase['engineering_run_ids'] if (ROOT/'runs'/rid/'online-archive').exists()]],
        primary_change='Inspect one terminal full source, apply the explicitly authorized prospective80GiB profile after fresh ownership/mount/capacity checks, and recompute only current-model recovery fixtures.',
        success_criteria='All relevant model/optimizer/RNG/pending/league archive hashes and full current-source cursor agree; new training0; latest real path/mount/terminal identity and physical reserve verified.')
    recovery=phase.get('interruption_recovery',{})
    if recovery.get('source_run_id')==a.source and recovery.get('full_CPU_recovery_passed'):
        cfg['interrupted_recovery_report']=recovery['report']
    directory=ROOT/'configs/TR12';directory.mkdir(exist_ok=True)
    cp=directory/f'source-audit-{index:03d}.json';pr=ROOT/'research/autonomy/preregistrations'/f'{identity}.json'
    assert not cp.exists() and not pr.exists();atomic_json(cp,cfg)
    atomic_json(pr,{'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,
        'max_raw_runs':1,'maximum_attempts':1,'requested_wall_seconds_max':1800,'allowed_job_kinds':['compact_audit'],
        'config_hashes':[canonical_hash(cfg)],'authority':AUTH,'source_run_id':a.source})
    tasks[identity]={'status':'registered','diagnostic':False,'run_ids':[],
        'preregistration_path':pr.relative_to(ROOT).as_posix(),'preregistration_sha256':sha256(pr)}
    validate_stage_job(ROOT,cfg,read_json(ROOT/'research/autonomy/policy.json'),s,False,False)
    elapsed=time.perf_counter()-start;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
    s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_SOURCE_AUDIT_REGISTRATION',
        'budget_hypothesis_id':'TR12','CPU_seconds':elapsed,'source_run_id':a.source})
    s['updated_at']=utcnow();atomic_json(sp,s)
    print({'config':cp.relative_to(ROOT).as_posix(),'source':a.source,'source_audit_index':index})


if __name__=='__main__':main()
