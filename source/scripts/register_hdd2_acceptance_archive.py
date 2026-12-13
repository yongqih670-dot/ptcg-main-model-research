import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_activation,validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp);p=read_json(root/'research/autonomy/policy.json')
if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect current job first')
validate_activation(root,p,s);validate_no_unreconciled_remote(root,s)
name='HDD2_CPU_ACCEPTANCE_EVIDENCE_ARCHIVE'
if name in s['research_stage']['engineering_tasks']:raise RuntimeError('Reconcile existing archive allowance')
source=root/'runs/20261026T174645Z_hdd2-CPU-metadata-repair_20549a';meta=read_json(source/'actual-readonly-acceptance-metadata.json');base=read_json(source/'config.json')
c={k:base[k] for k in ['project_path','host','port','user','identity_file']}
c.update(job_kind='server_artifact_archive',hypothesis_id=name,project_id='00000000-0000-0000-0000-4000ec5b6d9f',
    source_run_id=source.name,source_root='/srv/storage2/project_user/ptcg-hybrid-v3',workers=1,maximum_attempts=1,
    server_read_only=True,lossless_wire_compression=True,archive_source_sha256=sha256(root/'ptcg_lab/server_archive.py'),
    source_terminal_evidence={'path':(source/'remote-terminal-journal.json').relative_to(root).as_posix(),'sha256':sha256(source/'remote-terminal-journal.json')},
    required_hashes={k:v['sha256'] for k,v in meta['files'].items()},primary_change='Read-only full cold archive of alreadycompletedCPUrestoration/benchmark engineering artifacts after ownverifiedstop. No rerun, no additionalacceptance startup, oldcontrollerfailedandfeespreserved.',
    success_criteria='Allimmutable source bytes, proofstate, engineeringBO3, metadata andlogs local fullSHA/fysnc; exact originalsystemd journal; noCUDAorstrengthclaim.')
cp=root/'configs/hdd2-CPU-acceptance-cold-archive.json';atomic_json(cp,c);pp=root/f'research/autonomy/preregistrations/{name}.json'
atomic_json(pp,{'at':utcnow(),'hypothesis_id':name,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,'maximum_attempts':1,
    'allowed_job_kinds':['server_artifact_archive'],'requested_wall_seconds_max':900,'config_hashes':[canonical_hash(c)]})
s['research_stage']['engineering_tasks'][name]={'status':'registered','diagnostic':False,'run_ids':[],'preregistration_path':pp.relative_to(root).as_posix(),'preregistration_sha256':sha256(pp)}
validate_stage_job(root,c,p,s,False,False);validate_shared_server_job(root,c,s);atomic_json(sp,s);print({'config':str(cp),'compute_rerun':False,'server_writes':False})
