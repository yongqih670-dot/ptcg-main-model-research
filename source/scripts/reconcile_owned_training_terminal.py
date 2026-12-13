"""Read an actual terminal service receipt; never stop or relaunch a job."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.remote_lease import sync_remote_intent,validate_no_unreconciled_remote
p=argparse.ArgumentParser();p.add_argument('--run',required=True);args=p.parse_args()
root=Path(__file__).resolve().parents[1];run=(root/'runs'/args.run).resolve()
if run.parent!=root/'runs':raise ValueError('Run escaped project')
s=read_json(root/'research/autonomy/state.json')
if s.get('active_job'):raise RuntimeError('Collect local controller first')
c=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
params={'lease':lease,'manifest_sha256':sha256(run/'remote-training-manifest.json'),
    'module_sha256':read_json(run/'remote-source.json')['ptcg_lab/systemd_job.py']}
code='P='+repr(params)+r'''
import os,pathlib,hashlib,json,sys,time
root=pathlib.Path('/srv/storage1/project_user/ptcg-hybrid-v3');lease=P['lease'];job=root/'jobs'/lease['run_id']
for p in [root,root/'jobs',job,job/'control',job/'control/ptcg_lab',job/'control/ptcg_lab/systemd_job.py']:
 if p.is_symlink() or p.resolve()!=p or p.stat().st_uid!=os.getuid():raise ValueError('Owner/path differs')
if hashlib.sha256((job/'training-manifest.raw.json').read_bytes()).hexdigest()!=P['manifest_sha256']:raise ValueError('Manifest differs')
if hashlib.sha256((job/'control/ptcg_lab/systemd_job.py').read_bytes()).hexdigest()!=P['module_sha256']:raise ValueError('Identity checker changed')
if json.loads((job/'identity.json').read_text())!=lease['identity']:raise ValueError('Identity differs')
sys.path.insert(0,str(job/'control'))
from ptcg_lab import systemd_job
boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip();props=systemd_job.inspect_service(lease['unit'])
if systemd_job.identity(props,boot)!=lease['identity'] or not systemd_job.terminal(props):raise ValueError('Same actual invocation has not terminated')
files={}
for name in ['failure.json','progress.json','checkpoint-commits/index.json']:
 p=job/name
 if p.exists():
  if p.is_symlink() or p.stat().st_uid!=os.getuid() or p.stat().st_size>512*1024:raise ValueError('Metadata scope differs')
  raw=p.read_bytes();files[name]={'sha256':hashlib.sha256(raw).hexdigest(),'data':json.loads(raw)}
print(json.dumps({'service_properties':props,'host_boot_id':boot,'server_unix':time.time(),'files':files}))
'''
r=subprocess.run(ssh_command(c),input=code,text=True,capture_output=True,timeout=35)
if r.returncode:raise RuntimeError('Read-only exact terminal reconciliation failed: '+r.stderr[-400:])
actual=json.loads(r.stdout);receipt={**lease,'at':utcnow(),**{k:actual[k] for k in ['service_properties','host_boot_id','server_unix']}}
rp=run/'remote-terminal.json'
if rp.exists():raise RuntimeError('Preserve existing terminal receipt')
atomic_json(rp,receipt);lease.update(terminal_receipt_path=rp.relative_to(root).as_posix(),terminal_receipt_sha256=sha256(rp))
atomic_json(run/'remote-job.json',lease)
atomic_json(run/'terminal-metadata-observation.json',{'at':utcnow(),'run_id':run.name,'read_only':True,
    'identity':lease['identity'],'archive_terminal_admissible_now':True,**actual})
sync_remote_intent(root,s,run.name);validate_no_unreconciled_remote(root,s)
pending=root/'research/autonomy/engineering/TR06-control-accounting-pending-20261026.json';a=read_json(pending)
if a['status']=='pending_apply_after_active_runner_terminal':
    s['budget_used']['cpu_job_wall_hours']+=a['cpu_seconds_to_add']/3600
    s.setdefault('engineering_accounting',[]).append({'at':utcnow(),'event':'apply_TR06_controller_CPU_costs_once',
        'cpu_seconds_conservatively_charged':a['cpu_seconds_to_add'],'evidence_sha256_before':sha256(pending)})
    a.update(status='applied',applied_at=utcnow());atomic_json(pending,a)
s.update(updated_at=utcnow(),current_phase='TR06_TERMINAL_LOCAL_ARCHIVE_LONG_PATH_FAILURE',
    next_action='Preserve TR06 full outputs; originaltwoattempts consumed, no restart. Repair Windows long archive publication under actual path-length test; analyze invalid result, then a genuinely distinct preregistered scientific hypothesis.')
s['research_stage']['hypotheses']['TR06'].update(original_training_attempts_consumed=2,remaining_original_training_attempts=0)
atomic_json(root/'research/autonomy/state.json',s)
latest=read_json(root/'research/autonomy/latest-continuation.json');latest.update(at=utcnow(),current_phase=s['current_phase'],
    active_run_id=None,active_exec_session_id=None,active_job_identity=None,TR06_attempts_consumed=2,TR06_third_attempt_allowed=False,
    actual_terminal_receipt={'path':rp.relative_to(root).as_posix(),'sha256':sha256(rp)},
    actual_terminal_source_metadata=actual['files'],budget_snapshot=s['budget_used'],pending_control_CPU_accounting=None,next_action=s['next_action'])
atomic_json(root/'research/autonomy/latest-continuation.json',latest)
print({'run_id':run.name,'actual_service_state':actual['service_properties']['ActiveState'],
    'failure':actual['files'].get('failure.json',{}).get('data'),'progress':actual['files'].get('progress.json',{}).get('data'),
    'same_identity_terminal_verified':True,'third_attempt_allowed':False})
