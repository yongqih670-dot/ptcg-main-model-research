"""Preregister full read-only return of the failed original TR04 attempt."""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job

root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';state=read_json(sp)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
validate_no_unreconciled_remote(root,state)
source=root/'runs/20261025T153713Z_tr04-server-continuation_e45e90';observation=read_json(source/'terminal-metadata-observation.json')
if not observation.get('archive_terminal_admissible_now'):raise RuntimeError('Same-source terminal archive lock not currently satisfied')
identity='TR04_FAILED_ATTEMPT_ARCHIVE'
if identity in state['research_stage']['engineering_tasks']:raise RuntimeError('Recover existing registered archive; no duplicate task')
base=read_json(source/'config.json');origin=root/'runs'/base['original_training_run_id']
config={k:base[k] for k in ['project_path','project_id','host','port','user','identity_file']}
index=observation['files']['checkpoint-commits/index.json']['data'];point=index['commits'][-1]
if point['generation']!=0 or point['cursor']['trained_decisions']!=248128:raise RuntimeError('Reinspect unexpected new committed model before registering')
prefix=root/state['hybrid_execution']['compact_restore_prefix_path'];reuse=[]
for reference,local in [(point['checkpoint'],origin/'checkpoint.pt'),(point['prefix'],prefix),*[(r,origin/r['path']) for r in point['pending']]]:
    if local.stat().st_size!=reference['bytes'] or sha256(local)!=reference['sha256']:raise ValueError('Immutable local original differs')
    reuse.append({'path':reference['path'],'bytes':reference['bytes'],'sha256':reference['sha256'],'local_path':local.relative_to(root).as_posix()})
reuse.extend([{**reuse[0],'path':'checkpoint.pt'},{**reuse[1],'path':'archive-prefix.json'}])
config.update(job_kind='server_artifact_archive',hypothesis_id=identity,source_run_id=source.name,
    server_read_only=True,workers=1,maximum_attempts=1,archive_source_sha256=sha256(root/'ptcg_lab/server_archive.py'),
    source_terminal_evidence={'path':(source/'remote-terminal.json').relative_to(root).as_posix(),'sha256':sha256(source/'remote-terminal.json')},
    lossless_wire_compression=True,reuse_local_sources=reuse,
    required_hashes={'checkpoint.pt':point['checkpoint']['sha256'],'checkpoint-commits/index.json':observation['files']['checkpoint-commits/index.json']['sha256'],
        'failure.json':observation['files']['failure.json']['sha256'],'training-manifest.raw.json':sha256(source/'remote-training-manifest.json')},
    primary_change='Read-only archive every failed-attempt raw output, complete/incomplete trajectory and metadata. Reuse only exact local original bytes after cold server hash and fresh source identity; no cleanup or new model update.',
    success_criteria='All mutable outputs including partials retained locally with full raw hashes; source same terminal InvocationID and boot, original checkpoint unchanged; invalid TR04 cannot become successful by archive.')
cp=root/'configs/tr04-failed-attempt-archive.json';atomic_json(cp,config)
plan={'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,
    'allowed_job_kinds':['server_artifact_archive'],'maximum_attempts':1,'requested_wall_seconds_max':900,
    'config_hashes':[hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()],
    'no_new_training_attempt_or_remote_cleanup':True,'source_failure_and_all_prior_costs_preserved':True,
    'success_criteria':config['success_criteria']}
pr=root/'research/autonomy/preregistrations'/f'{identity}.json';atomic_json(pr,plan)
state['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(root).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(root,config,read_json(root/'research/autonomy/policy.json'),state,False,False);validate_shared_server_job(root,config,state)
state.update(updated_at=utcnow(),current_phase='TR04_FAILED_ATTEMPT_ARCHIVE_REGISTERED',
    next_action='Run bounded900s CPU read-only full failure archive. Then mark originalTR04 hypothesis invalid due incomplete262144 target and lost final attempt; keep valid-hypothesis streak3, all old costs/raw runs/stops, champion/final pools. Analyze before selecting a distinct new hypothesis; never restart TR04.')
atomic_json(sp,state)
print({'config':str(cp),'wall_seconds_max':900,'read_only':True,'source':source.name,'reusable_exact_local_files':len(reuse),'no_new_scientific_attempt':True})
