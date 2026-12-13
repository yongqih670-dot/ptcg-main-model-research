"""After TR10 terminal, register/commit one bounded immutable scale audit."""
import argparse
import copy
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job

root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser();parser.add_argument('--commit-run');args=parser.parse_args()
sp=root/'research/autonomy/state.json';s=read_json(sp)
if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect current heavy job first')
validate_no_unreconciled_remote(root,s)
name='ACTUAL_PPO_UNIQUE_VOLUME_RECONCILIATION_TR01_TR10'
def ev(path):
    path=Path(path)
    if not path.is_absolute():path=root/path
    return dict(path=path.relative_to(root).as_posix(),sha256=sha256(path))

if args.commit_run:
    task=s['research_stage']['engineering_tasks'][name]
    if task['run_ids']!=[args.commit_run]:raise ValueError('Commit only the registered original accounting audit')
    run=root/'runs'/args.commit_run
    if run.resolve().parent!=root/'runs':raise ValueError('Audit outside project')
    m=read_json(run/'metrics.json');ref=m['proposal'];proposal=root/ref['path']
    if not m.get('complete') or m['optimizer_steps']!=0 or sha256(proposal)!=ref['sha256']:
        raise ValueError('Actual complete immutable volume audit required')
    oldpath=root/m['legacy_ledger']['path']
    if sha256(oldpath)!=m['legacy_ledger']['sha256']:raise ValueError('Legacy ledger changed before commit')
    backup=root/'research/autonomy/volume-revisions/actual-coverage-20261027/CURRENT_VOLUME.original.json'
    if backup.exists():raise RuntimeError('Accounting revision already exists; reconcile instead of repeating')
    backup.parent.mkdir(parents=True,exist_ok=True)
    with backup.open('xb') as stream:
        stream.write(oldpath.read_bytes());stream.flush()
        import os
        os.fsync(stream.fileno())
    if sha256(backup)!=m['legacy_ledger']['sha256']:raise ValueError('Original volume bytes not preserved')
    new=read_json(proposal);new['legacy_ledger_preserved_reference']=ev(backup)
    # Amounts alone are corrected; no old source/result/attempt/fee is edited.
    atomic_json(oldpath,new)
    receipt=backup.parent/'receipt.json'
    atomic_json(receipt,dict(at=utcnow(),scope='Scale accounting correction only, no historical scientific reclassification',
        original_canonical_location=m['legacy_ledger'],preserved_original_bytes=ev(backup),
        new_canonical_ledger=ev(oldpath),actual_audit=ev(run/'metrics.json'),
        corrected_actual_unique_training_decisions=new['actual_unique_training_decisions'],
        historical_result_files_attempts_cost_records_and_stop_decisions_unchanged=True,
        champion_run_id=s['champion_run_id'],release_anchor_run_id=s['release_anchor_run_id'],
        completed_valid_hypotheses=s['research_stage']['completed_valid_hypotheses'],
        consecutive_valid_hypotheses_without_promotion=s['research_stage']['consecutive_valid_hypotheses_without_promotion']))
    before={k:copy.deepcopy(s[k]) for k in ['champion_run_id','release_anchor_run_id']}
    s['scale_ledger']=ev(oldpath)
    s['scale_ledger']['actual_coverage_audit']=ev(run/'metrics.json')
    s['scale_ledger']['revision_receipt']=ev(receipt)
    task.update(status='completed',completed_at=utcnow(),result_evidence=ev(run/'metrics.json'))
    c=read_json(root/'research/autonomy/latest-continuation.json')
    pending=c.get('pending_preparation_accounting')
    if pending and not any(e.get('event')==pending['event'] for e in s.get('engineering_events',[])):
        s['budget_used']['cpu_job_wall_hours']+=pending['conservative_CPU_seconds']/3600
        s.setdefault('engineering_events',[]).append(dict(at=utcnow(),**pending))
    if any(s[k]!=v for k,v in before.items()):raise ValueError('Protected champion changed')
    s.update(updated_at=utcnow(),next_action='Finish applicable original TR10 result/archive/evaluation tasks, report then pause original Goal per latest human request. No next hypothesis or additional training attempt.')
    atomic_json(sp,s)
    c.update(at=utcnow(),scale_ledger=ev(oldpath),scale_ledger_requires_actual_optimizer_coverage_audit=False,
        actual_project_unique_PPO_trained_decisions=new['actual_unique_training_decisions'],
        actual_volume_audit=ev(run/'metrics.json'),pending_preparation_accounting=None,
        budget_snapshot=s['budget_used'],next_action=s['next_action'],last_goal_turn_classification='progress')
    atomic_json(root/'research/autonomy/latest-continuation.json',c)
    print(dict(actual_unique=new['actual_unique_training_decisions'],prior_legacy_preserved=ev(backup),scientific_results_stops_and_champion_unchanged=True))
    raise SystemExit(0)

if name in s['research_stage']['engineering_tasks']:raise RuntimeError('Existing accounting audit must be reconciled')
second='20261027T094058Z_tr10-original-second-actual-counter_2063d8'
first='20261027T073939Z_tr10-lambda1-diagnostic_df4705'
if not (root/'runs'/second/'attempts.json').exists():raise RuntimeError('Original second is not terminal')
for rid in [first,second]:validate_no_unreconciled_remote(root,{'remote_job':read_json(root/'runs'/rid/'remote-job.json')})
ledger=root/'research/autonomy/CURRENT_VOLUME.json';old=read_json(ledger);families=[];evidence=[]
for row in old['families']:
    identity=row['hypothesis_id'];item=dict(hypothesis_id=identity,expected_consumed_decisions=row['trained_unique_decisions'],expected_updates=row['PPO_updates'])
    if identity in ['TR01','TR02','TR03','TR04']:
        path=root/'runs'/row['canonical_training_family']/'training-updates.json'
        item.update(kind='trace',**ev(path))
    elif identity=='TR09':
        path=root/'runs/20261027T043431Z_tr09-hdd2-original-second_dd63bc/remote-results/training-updates.json'
        item.update(kind='trace',**ev(path))
    elif identity=='TR06':item.update(kind='zero')
    else:
        forensic={'TR05':'20261025T193613Z_tr05-full-forensics_532d03',
            'TR07':'20261026T021233Z_tr07-full-terminal-forensics_b7fdaf',
            'TR08':'20261026T123134Z_tr08-full-cold-postmortem_ac7d6f'}[identity]
        fr=root/'runs'/forensic;a=read_json(fr/'analysis.json');cfg=read_json(fr/'config.json')
        digest=a['source_point']['checkpoint']['sha256'] if identity=='TR08' else a['published_checkpoint_sha256']
        item.update(kind='file_checkpoint',path=f"runs/{cfg['archive_run_id']}/archive/checkpoint-commits/objects/cp-{digest}.pt",sha256=digest)
        evidence.extend([ev(fr/'analysis.json'),ev(fr/'config.json')])
    families.append(item)
ref=read_json(root/'runs'/second/'latest-remote-observation-reference.json')
if sha256(root/ref['path'])!=ref['sha256']:raise ValueError('Final original second observation changed')
observation=read_json(root/ref['path']);point=observation['files']['checkpoint-commits/index.json']['data']['commits'][-1]
digest=point['checkpoint']['sha256'];found=[]
for rid in [second,first]:
    archive=root/'runs'/rid/'online-archive'
    for ackpath in archive.rglob('acks/*.json'):
        ack=read_json(ackpath)
        if ack['sha256']==digest and ack['object'].startswith('checkpoint-commits/objects/cp-'):
            found.append(dict(kind='online_checkpoint',hypothesis_id='TR10',sha256=digest,
                ACK=ev(ackpath),archive_root=archive.relative_to(root).as_posix(),
                expected_consumed_decisions=point['cursor']['trained_decisions'],expected_updates=point['cursor']['version']))
if not found:raise RuntimeError('Latest committed TR10 checkpoint requires complete local archive before accounting')
families.append(found[0]);evidence.extend([ref,ev(root/'runs'/second/'remote-terminal.json')])
cfg=dict(project_path=str(root),job_kind='compact_audit',audit_variant='actual_unique_PPO_volume',hypothesis_id=name,
    workers=1,maximum_attempts=1,engineering_only=True,no_training_updates=True,model_selection_forbidden=True,
    legacy_ledger=ev(ledger),families=families,input_evidence=evidence,TR10_canonical_family=first,
    primary_change='Read-only exact successful optimizer coverage across canonical TR01-TR10 histories; preserve all old evidence and scientific conclusions.',
    success_criteria='One180s CPU job, all original trace/checkpoint SHA and versions, no training/model inference. Produce proposed corrected scale ledger, preserve legacy cursor/fees/attempts/stops.')
cp=root/'configs/actual-unique-PPO-volume-audit.json';pr=root/f'research/autonomy/preregistrations/{name}.json'
atomic_json(cp,cfg);atomic_json(pr,dict(at=utcnow(),hypothesis_id=name,research=False,final=False,diagnostic=False,
    max_raw_runs=1,maximum_attempts=1,requested_wall_seconds_max=180,allowed_job_kinds=['compact_audit'],config_hashes=[canonical_hash(cfg)]))
s['research_stage']['engineering_tasks'][name]=dict(status='registered',diagnostic=False,run_ids=[],
    preregistration_path=pr.relative_to(root).as_posix(),preregistration_sha256=sha256(pr))
validate_stage_job(root,cfg,read_json(root/'research/autonomy/policy.json'),s,False,False)
atomic_json(sp,s)
print(dict(config=str(cp),scientific_attempts_added=0,old_results_costs_attempts_and_stops_preserved=True))
