"""Forward one finite read-only clock-position repair, zero original data sent."""
import sys,time
from datetime import datetime
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_activation,validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp);policy=read_json(root/'research/autonomy/policy.json')
if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect prior archive first')
validate_activation(root,policy,s);validate_no_unreconciled_remote(root,s)
name='TR09_FIRST_FULL_TERMINAL_ARCHIVE';row=s['research_stage']['engineering_tasks'][name]
rid='20261026T180229Z_tr09-original-full-evidence_0b9602'
if row['run_ids']!=[rid]:raise RuntimeError('One actual zero-inventory archive failure required')
run=root/'runs'/rid;a=read_json(run/'attempts.json')
if len(a)!=1 or a[0]['status']!='failed' or (run/'inventory.json').exists() or (run/'file-receipts.json').exists():raise ValueError('Data transfer might have started; no reset')
if 'line 114' not in (run/'remote-read-errors.log').read_text():raise ValueError('Different archive failure')
c=read_json(run/'config.json');deadline=datetime.fromisoformat(read_json(run/'experiment.json')['created_at']).timestamp()+900
remaining=min(deadline-time.time(),900-a[0]['seconds'])
if remaining<180:raise ValueError('Original read-only archive scope expired')
c.update(archive_source_sha256=sha256(root/'ptcg_lab/server_archive.py'),archive_repair_parent_run_ids=[rid],
    archive_scope_seconds_max=900,archive_original_absolute_deadline=deadline,
    primary_change='One forwardread-onlyarchive repair: evaluate unchanged5s clocktransportguard at scriptentry, before sourceownership/systemdqueries; keeporiginalabsolute900sdeadline and5.265sfailedcost; no sourcewrites or scienceattempt.')
cp=root/'configs/tr09-first-terminal-archive-clock-repair.json';atomic_json(cp,c)
prior=root/row['preregistration_path'];p=read_json(prior);pp=root/f'research/autonomy/preregistrations/{name}-forward-clock-position-repair.json'
if pp.exists():raise RuntimeError('Do not reset read-only archive repair allowance')
atomic_json(pp,{**p,'at':utcnow(),'max_raw_runs':2,'forward_one_additional_readonly_repair_max':1,
    'config_hashes':[*p['config_hashes'],canonical_hash(c)],'prior_plan':{'path':prior.relative_to(root).as_posix(),'sha256':sha256(prior)},
    'original_absolute_deadline':deadline,'total_seconds_cap':900,'old_failed_seconds_preserved':a[0]['seconds']})
row.update(preregistration_path=pp.relative_to(root).as_posix(),preregistration_sha256=sha256(pp))
validate_stage_job(root,c,policy,s,False,False);validate_shared_server_job(root,c,s);atomic_json(sp,s)
print({'config':str(cp),'wall_seconds_max':int(remaining),'original900sboundary_unchanged':True,'scientific_attempts_added':0})
