"""Register/commit the new-family-only audit after complete TR11 training."""
import argparse
from pathlib import Path
import shutil
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

p=argparse.ArgumentParser();p.add_argument('--training-run');p.add_argument('--commit-run');a=p.parse_args()
sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
assert not s.get('active_job') and not s.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
validate_no_unreconciled_remote(ROOT,s)
name='TR11_INCREMENTAL_ACTUAL_VOLUME_AUDIT';ledger=ROOT/'research/autonomy/CURRENT_VOLUME.json'
if a.commit_run:
    task=s['research_stage']['engineering_tasks'][name];assert task['run_ids']==[a.commit_run]
    run=ROOT/'runs'/a.commit_run;m=read_json(run/'metrics.json');ref=m['proposal']
    assert m['complete'] and sha256(ROOT/ref['path'])==ref['sha256']
    assert sha256(ledger)==m['ledger_before']['sha256']
    folder=ROOT/'research/autonomy/volume-revisions/TR11-new-actual-coverage-20261027';assert not folder.exists();folder.mkdir()
    backup=folder/'CURRENT_VOLUME.before-TR11.json';shutil.copy2(ledger,backup)
    assert sha256(backup)==m['ledger_before']['sha256']
    proposed=read_json(ROOT/ref['path']);old=read_json(ledger)
    assert proposed['families'][:-1]==old['families']
    proposed['TR11_incremental_audit']={'path':(run/'metrics.json').relative_to(ROOT).as_posix(),'sha256':sha256(run/'metrics.json')}
    proposed['pre_TR11_ledger_preserved']={'path':backup.relative_to(ROOT).as_posix(),'sha256':sha256(backup)}
    atomic_json(ledger,proposed)
    task.update(status='completed',completed_at=utcnow(),result_evidence=proposed['TR11_incremental_audit'])
    s['scale_ledger']={'path':ledger.relative_to(ROOT).as_posix(),'sha256':sha256(ledger),
        'TR11_incremental_audit':proposed['TR11_incremental_audit']}
    s.update(updated_at=utcnow(),actual_project_unique_PPO_trained_decisions=proposed['actual_unique_training_decisions'],
        actual_project_PPO_updates=proposed['total_committed_PPO_updates'])
    atomic_json(sp,s)
    x=read_json(ROOT/'research/autonomy/latest-continuation.json')
    x.update(at=utcnow(),scale_ledger=s['scale_ledger'],actual_project_unique_PPO_trained_decisions=proposed['actual_unique_training_decisions'],
        actual_project_PPO_updates=proposed['total_committed_PPO_updates'],TR11_new_actual_unique_PPO_decisions=m['new_actual_unique_PPO_decisions'])
    atomic_json(ROOT/'research/autonomy/latest-continuation.json',x)
    print({'project_actual_unique':proposed['actual_unique_training_decisions'],'TR11_new_actual_unique':m['new_actual_unique_PPO_decisions'],
        'parent_not_recounted':32782,'gradient_health_passed':m['policy_gradient_health_passed']});sys.exit(0)
assert a.training_run and name not in s['research_stage']['engineering_tasks']
run=ROOT/'runs'/a.training_run;m=read_json(run/'metrics.json');assert m['complete'] and m['new_actual_unique_PPO_decisions']>=16384
assert run.name in s['research_stage']['hypotheses']['TR11']['run_ids']
evidence=[(run/n).relative_to(ROOT).as_posix() for n in ['metrics.json','config.json','remote-job.json','remote-terminal.json',
    'remote-results/training-updates.json','remote-results/milestones/49166/manifest.json']]
evidence+=['research/autonomy/CURRENT_VOLUME.json','runs/20261027T094058Z_tr10-original-second-actual-counter_2063d8/remote-results/training-updates.json']
family=[rid for rid in s['research_stage']['hypotheses']['TR11']['run_ids'] if read_json(ROOT/'runs'/rid/'config.json')['job_kind']=='remote_train_ppo']
c={'project_path':str(ROOT),'job_kind':'compact_audit','audit_variant':'continuous_result_audit',
    'hypothesis_id':name,'budget_hypothesis_id':'TR11','workers':1,'maximum_attempts':1,
    'engineering_only':True,'no_training_updates':True,'model_selection_forbidden':True,
    'training_run_id':run.name,'training_family_members':family,'ledger_path':ledger.relative_to(ROOT).as_posix(),
    'input_evidence':{n:sha256(ROOT/n) for n in evidence},
    'primary_change':'Verify full terminal checkpoint and optimizer coverage; add only genuinely newTR11 successfulfirstepoch decisions.',
    'success_criteria':'Exact model/checkpoint match, all RNG/optimizer present, inherited5updates excluded, newBO3identity deduplication and gradient-health report; oldledger bytes preserved.'}
cp=ROOT/'configs/tr11-incremental-volume-audit.json';pr=ROOT/'research/autonomy/preregistrations'/f'{name}.json'
assert not cp.exists() and not pr.exists();atomic_json(cp,c)
atomic_json(pr,{'at':utcnow(),'hypothesis_id':name,'research':False,'final':False,'diagnostic':False,
    'max_raw_runs':1,'maximum_attempts':1,'requested_wall_seconds_max':180,'allowed_job_kinds':['compact_audit'],'config_hashes':[canonical_hash(c)]})
s['research_stage']['engineering_tasks'][name]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(ROOT).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(ROOT,c,read_json(ROOT/'research/autonomy/policy.json'),s,False,False)
atomic_json(sp,s);print(cp.relative_to(ROOT).as_posix())
