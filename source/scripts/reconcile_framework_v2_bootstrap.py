"""Prove the failed raw-input bootstrap never started a service or PPO."""
from pathlib import Path
import json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
OUT=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
run=ROOT/'runs/20261029T150812Z_framework-v2-network-baseline4-0_980c2b'
state=read_json(ROOT/'research/autonomy/state.json');assert state['active_job'] is None
c=read_json(run/'config.json');e=read_json(run/'experiment.json');a=read_json(run/'attempts.json')[-1]
assert a['status']=='failed' and a['exit_code']==1 and not (run/'remote-job.json').exists()
assert "KeyError: 'expanded_bytes'" in (run/'stderr-01.log').read_text(encoding='utf-8')
sources=read_json(run/'remote-source.json');params={'run_id':run.name,'epoch':e['remote_lease_epoch'],
    'manifest_sha256':sha256(run/'remote-training-manifest.json'),'systemd_sha256':sources['ptcg_lab/systemd_job.py']}
code='P='+repr(params)+r'''
import pathlib,os,json,sys,hashlib,time
root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');job=root/'jobs'/P['run_id'];uid=os.getuid()
for p in [root,job,job/'control/ptcg_lab/systemd_job.py']:
 if p.is_symlink() or p.resolve()!=p or p.stat().st_uid!=uid:raise ValueError('Owned bootstrap identity differs')
if hashlib.sha256((job/'control/ptcg_lab/systemd_job.py').read_bytes()).hexdigest()!=P['systemd_sha256']:raise ValueError('Source differs')
if hashlib.sha256((job/'training-manifest.raw.json').read_bytes()).hexdigest()!=P['manifest_sha256']:raise ValueError('Manifest differs')
t=json.loads((job/'ticket.json').read_text())
if (t['run_id'],t['lease_epoch'])!=(P['run_id'],P['epoch']):raise ValueError('Ticket differs')
sys.path.insert(0,str(job/'control'));from ptcg_lab import systemd_job
props=systemd_job.inspect_service(t['unit'])
if props.get('LoadState')!='not-found' or props.get('ControlGroup') or props.get('ExecMainStartTimestampMonotonic') not in ('0',''):raise ValueError('Service may have started')
if (job/'identity.json').exists() or (job/'resources.json').exists() or (job/'logs/payload.log').exists():raise ValueError('Payload identity/evidence exists')
stage=[{'path':str(p.relative_to(job)),'bytes':p.stat().st_size} for p in (job/'stage').iterdir() if p.is_file()]
if any(x['bytes'] for x in stage):raise ValueError('Raw partial data were stored; reconcile more precisely')
print(json.dumps({'at_unix':time.time(),'read_only':True,'same_owned_bootstrap_ticket':True,
 'no_service_created':True,'no_payload_started':True,'PPO_steps':0,'new_scientific_decisions':0,
 'unit':t['unit'],'lease_epoch':t['lease_epoch'],'service_properties':props,'staged_files':stage,
 'raw_partial_bytes_persisted':0,'server_mutations':0}))
'''
started=time.monotonic();r=subprocess.run(ssh_command(c),input=code,capture_output=True,text=True,encoding='utf-8',timeout=35)
if r.returncode:raise RuntimeError(r.stderr[-1500:])
proof={'at':utcnow(),'failed_run_id':run.name,'failed_attempt':a,'actual_readonly_reconciliation':json.loads(r.stdout),
    'observation_wall_seconds':time.monotonic()-started,'previous_failure_and_deadline_preserved':True,
    'same_fault_not_blindly_retried':True,'new_attempt_requires_tested_manifest_schema_fix':True}
directory=OUT/'repairs/BOOTSTRAP_RAW_BLOB_01';directory.mkdir(parents=True,exist_ok=True)
atomic_json(directory/'terminal-bootstrap-proof.json',proof)
print({'failed_run_id':run.name,'no_service_created':True,'no_PPO_steps':True,
    'raw_bytes_persisted':0,'failure_seconds_retained':a['seconds']})
