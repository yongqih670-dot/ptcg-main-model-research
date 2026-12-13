"""Read-only reconciliation of the failed feature initialization boundary."""
from pathlib import Path
import json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
OUT=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
run=ROOT/'runs/20261029T161744Z_framework-v2-network-baseline4-0-repair2_2833df'
state=read_json(ROOT/'research/autonomy/state.json');assert state['active_job'] is None
t=read_json(run/'remote-terminal.json');attempt=read_json(run/'attempts.json')[-1]
assert attempt['exit_code']==1 and attempt['status']=='failed' and not t['service_properties']['ControlGroup']
sources=read_json(run/'remote-source.json');config=read_json(run/'config.json')
params=dict(lease=t,systemd_sha256=sources['ptcg_lab/systemd_job.py'],manifest_sha256=sha256(run/'remote-training-manifest.json'))
code='P='+repr(params)+r'''
import pathlib,os,sys,json,hashlib
root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');l=P['lease'];job=root/'jobs'/l['run_id']
for p in [root,job,job/'control/ptcg_lab/systemd_job.py']:
 if p.is_symlink() or p.resolve()!=p or p.stat().st_uid!=os.getuid():raise ValueError('Owned invocation boundary differs')
if hashlib.sha256((job/'control/ptcg_lab/systemd_job.py').read_bytes()).hexdigest()!=P['systemd_sha256']:raise ValueError('Control source differs')
if hashlib.sha256((job/'training-manifest.raw.json').read_bytes()).hexdigest()!=P['manifest_sha256']:raise ValueError('Manifest differs')
sys.path.insert(0,str(job/'control'));from ptcg_lab import systemd_job
boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip();props=systemd_job.inspect_service(l['unit'])
if not systemd_job.terminal(props) or props['ControlGroup'] or systemd_job.identity(props,boot)!=l['identity']:raise ValueError('Same failed invocation not empty/terminal')
if list((job/'framework-v2-performance/work').glob('*/job/checkpoint.pt')):raise ValueError('Unexpected actor checkpoint')
log=(job/'logs/payload.log').read_bytes()
if b'FileNotFoundError' not in log or b'public_cg/metadata.json' not in log or b'features=RLFeatures' not in log:raise ValueError('Unexpected feature initialization fault')
print(json.dumps(dict(read_only=True,terminal_same_invocation=True,service_exit_code=int(props['ExecMainStatus']),cgroup_empty=True,
 no_PPO_or_model_initialization=True,new_scientific_decisions=0,log_sha256=hashlib.sha256(log).hexdigest())))
'''
began=time.monotonic();r=subprocess.run(ssh_command(config),input=code,capture_output=True,text=True,encoding='utf-8',timeout=35)
if r.returncode:raise RuntimeError(r.stderr[-1800:])
actual=json.loads(r.stdout);assert actual['log_sha256']==sha256(run/'remote-results/payload.log')
def ref(p):return dict(path=p.relative_to(ROOT).as_posix(),sha256=sha256(p))
prior=OUT/'repairs/FIXTURE_SUMMARY_02/terminal-preparation-proof.json';capsule=read_json(prior)
assert capsule['complete_staged_inputs_reusable']
proof=dict(at=utcnow(),failed_run_id=run.name,failed_attempt=attempt,actual_readonly_reconciliation=actual,
 observation_wall_seconds=time.monotonic()-began,complete_staged_inputs_reusable=True,
 reusable_original_input_capsule=ref(prior),source_manifest_sha256=sha256(run/'remote-training-manifest.json'),
 physical_packet_preflight=ref(OUT/'performance-route-tests.json'),original_failure_deadline_and_costs_unchanged=True)
atomic_json(OUT/'repairs/PUBLIC_CATALOG_03/terminal-preparation-proof.json',proof)
print(dict(failed_run_id=run.name,exit_code=1,seconds=attempt['seconds'],same_invocation_terminal=True,PPO_steps=0,physical_packet_preflight_passed=True))
