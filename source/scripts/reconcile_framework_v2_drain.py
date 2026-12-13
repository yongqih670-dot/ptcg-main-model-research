"""Read-only identity and retained post-update evidence for a failed replay."""
from pathlib import Path
import json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
OUT=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
run=ROOT/'runs/20261029T163755Z_framework-v2-network-baseline4-0-repair3_49f67d'
state=read_json(ROOT/'research/autonomy/state.json');assert state['active_job'] is None
t=read_json(run/'remote-terminal.json');a=read_json(run/'attempts.json')[-1]
assert a['status']=='failed' and a['exit_code']==1 and not t['service_properties']['ControlGroup']
params=dict(lease=t,systemd_sha256=read_json(run/'remote-source.json')['ptcg_lab/systemd_job.py'],manifest_sha256=sha256(run/'remote-training-manifest.json'))
code='P='+repr(params)+r'''
import pathlib,os,sys,json,hashlib
root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');l=P['lease'];job=root/'jobs'/l['run_id']
for p in [root,job,job/'control/ptcg_lab/systemd_job.py']:
 if p.is_symlink() or p.resolve()!=p or p.stat().st_uid!=os.getuid():raise ValueError('Owned invocation boundary differs')
if hashlib.sha256((job/'control/ptcg_lab/systemd_job.py').read_bytes()).hexdigest()!=P['systemd_sha256']:raise ValueError('Control source differs')
if hashlib.sha256((job/'training-manifest.raw.json').read_bytes()).hexdigest()!=P['manifest_sha256']:raise ValueError('Manifest differs')
sys.path.insert(0,str(job/'control'));from ptcg_lab import systemd_job
boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip();props=systemd_job.inspect_service(l['unit'])
if not systemd_job.terminal(props) or props['ControlGroup'] or systemd_job.identity(props,boot)!=l['identity']:raise ValueError('Failed invocation not empty/terminal')
log=(job/'logs/payload.log').read_bytes()
if b'TimeoutError: Bounded drain: checkpointed_backpressure' not in log:raise ValueError('Different failure')
paths=list((job/'framework-v2-performance/work').glob('*/job/checkpoint-commits/index.json'))
if len(paths)!=1:raise ValueError('Unique original post-update index absent')
path=paths[0];raw=path.read_bytes();index=json.loads(raw)
if len(index['commits'])!=2 or index['commits'][-1]['cursor']['version']!=12:raise ValueError('Post-update state not retained')
refs=[]
for c in index['commits']:
 for r in [c['checkpoint'],c['prefix'],*c['pending']]:
  p=path.parent.parent/r['path'];s=p.stat()
  if p.is_symlink() or s.st_uid!=os.getuid() or s.st_size!=r['bytes']:raise ValueError('Retained reference metadata differs')
  refs.append(r)
print(json.dumps(dict(read_only=True,terminal_same_invocation=True,cgroup_empty=True,service_exit_code=int(props['ExecMainStatus']),
 post_update_checkpoint_retained=True,two_index_points_retained=True,retained_reference_entries=len(refs),
 full_restore_reexecuted=False,metadata_only_reference_observation=True,
 retained_index_sha256=hashlib.sha256(raw).hexdigest(),retained_cursors=[c['cursor'] for c in index['commits']],
 log_sha256=hashlib.sha256(log).hexdigest(),disposable_engineering_positive_update=True,new_scientific_decisions=0)))
'''
began=time.monotonic();r=subprocess.run(ssh_command(read_json(run/'config.json')),input=code,capture_output=True,text=True,encoding='utf-8',timeout=35)
if r.returncode:raise RuntimeError(r.stderr[-1800:])
actual=json.loads(r.stdout);assert actual['log_sha256']==sha256(run/'remote-results/payload.log')
def ref(p):return dict(path=p.relative_to(ROOT).as_posix(),sha256=sha256(p))
proof=dict(at=utcnow(),failed_run_id=run.name,failed_attempt=a,actual_readonly_reconciliation=actual,
 observation_wall_seconds=time.monotonic()-began,complete_staged_inputs_reusable=True,
 original_input_capsule=ref(OUT/'repairs/FIXTURE_SUMMARY_02/terminal-preparation-proof.json'),
 source_manifest_sha256=sha256(run/'remote-training-manifest.json'),old_ticket_or_failure_costs_changed=False,
 retest_scope='New disposable fixed-input engineering measurement from protocol parent; no continuation or rollback of TR12/LM02; failed v12 engineering state preserved and never promoted.')
atomic_json(OUT/'repairs/NETWORK_DRAIN_04/terminal-drain-proof.json',proof)
print(dict(failed_run_id=run.name,seconds=a['seconds'],terminal_same_invocation=True,post_update_v12_retained=True,scientific_decisions=0))
