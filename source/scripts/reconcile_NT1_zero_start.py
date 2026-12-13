"""Read exact failed startup, then bind its terminal invocation without retrying."""
from pathlib import Path
import copy,json,subprocess,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command

def inspect(run_id):
 run=R/'runs'/run_id;lease=read_json(run/'remote-job.json');cfg=read_json(run/'config.json')
 assert cfg['forward_phase']=='NT1' and cfg['engineering_only'] and lease['identity'] is None
 p={'run':run_id,'lease':lease,'manifest':sha256(run/'remote-training-manifest.json')}
 code='P='+repr(p)+r'''
from pathlib import Path
import json,os,sys,subprocess,signal,time,hashlib
signal.alarm(40)
r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');j=r/'jobs'/P['run']
assert r.resolve()==r and j.resolve().is_relative_to(r) and r.stat().st_uid==j.stat().st_uid==os.getuid()==1005
assert json.loads((r/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(r)}
t=json.loads((j/'ticket.json').read_text());assert (t['run_id'],t['lease_epoch'],t['unit'])==(P['run'],P['lease']['lease_epoch'],P['lease']['unit'])
assert hashlib.sha256((j/'training-manifest.raw.json').read_bytes()).hexdigest()==P['manifest']==t['manifest_sha256']
sys.path.insert(0,str(j/'control'));from ptcg_lab.systemd_job import inspect_service,identity,terminal
props=inspect_service(t['unit']);boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip();handle=identity(props,boot)
assert props['LoadState']=='loaded' and terminal(props) and not props['ControlGroup']
command=subprocess.run(['systemctl','--user','show',t['unit'],'--property=ExecStart,ExecMainPID'],capture_output=True,text=True,check=True,timeout=10).stdout
assert str(j/'control/training_worker.py') in command and str(j/'ticket.json') in command
stderr=(j/'stderr.log').read_text() if (j/'stderr.log').exists() else ''
files={n:(j/n).exists() for n in ['payload-config.json','checkpoint.pt','recovery-v2.json','engine.log','training-updates.json','latest-exact-GPU-restore.json']}
assert not any(files.values()),'This is not a zero-payload startup failure'
units=json.loads(subprocess.run(['systemctl','--user','list-units','--all','--type=service','--no-pager','--output=json','ptcg-hybrid-*.service'],capture_output=True,text=True,check=True,timeout=10).stdout)
active=[{'unit':u['unit'],'active':u['active'],'sub':u['sub']} for u in units if u.get('active') in ('active','activating','reloading','deactivating') and u.get('sub')!='exited']
assert not active
print(json.dumps({'server_unix':time.time(),'host_boot_id':boot,'identity':handle,'service_properties':props,'verified_ExecStart':command,
 'ticket_sha256':hashlib.sha256((j/'ticket.json').read_bytes()).hexdigest(),'manifest_sha256':P['manifest'],'payload_files':files,
 'no_new_scientific_decisions_or_optimizer_steps':True,'no_active_owned_services':active,'stderr':stderr[-6000:],'read_only':True}))
'''
 began=time.monotonic();result=subprocess.run(ssh_command(cfg),input=code,text=True,capture_output=True,timeout=45)
 if result.returncode:raise RuntimeError(result.stderr[-2200:])
 obs=json.loads(result.stdout);obs.update(at=utcnow(),measured_terminal_support_CPU_seconds=time.monotonic()-began)
 path=run/'ZERO_START_TERMINAL_OBSERVATION.json';assert not path.exists();atomic_json(path,obs)
 print(json.dumps({'observed':True,'run_id':run_id,'identity':obs['identity'],'payload_files':obs['payload_files'],'stderr':obs['stderr'][-2000:]}))

def seal(run_id):
 from ptcg_lab.remote_lease import validate_no_unreconciled_remote
 run=R/'runs'/run_id;s=read_json(R/'research/autonomy/state.json')
 assert not s.get('active_job') and not s.get('active_run_id'),'Wait for original runner closure'
 obs=read_json(run/'ZERO_START_TERMINAL_OBSERVATION.json');lease=read_json(run/'remote-job.json')
 assert lease['identity'] is None and obs['no_new_scientific_decisions_or_optimizer_steps'] and not any(obs['payload_files'].values())
 assert time.time()-obs['server_unix']<1800
 original=run/'ORIGINAL_UNBOUND_REMOTE_INTENT.json';assert not original.exists();original.write_bytes((run/'remote-job.json').read_bytes())
 receipt={**lease,'identity':obs['identity'],'server_unix':obs['server_unix'],'host_boot_id':obs['host_boot_id'],'service_properties':obs['service_properties'],
  'reason':'Exact owned startup invocation failed before payload; independent read-only identity and empty cgroup proof','observation_sha256':sha256(run/'ZERO_START_TERMINAL_OBSERVATION.json')}
 path=run/'remote-terminal-zero-start-reconciled.json';atomic_json(path,receipt)
 lease.update(identity=obs['identity'],terminal_receipt_path=path.relative_to(R).as_posix(),terminal_receipt_sha256=sha256(path))
 atomic_json(run/'remote-job.json',lease);validate_no_unreconciled_remote(R,{'remote_job':lease})
 assert s['remote_job']['run_id']==run_id
 s['remote_job']=lease;s['last_run_id']=run_id;s['status']='active';s['current_phase']='NT1_STARTUP_DIFFERENCE_REPAIR'
 s['budget_used']['cpu_job_wall_hours']+=obs['measured_terminal_support_CPU_seconds']/3600
 phase=s['forward_phases']['NT1'];phase.setdefault('zero_start_failures',[]).append({'run_id':run_id,'observation':{'path':(run/'ZERO_START_TERMINAL_OBSERVATION.json').relative_to(R).as_posix(),'sha256':sha256(run/'ZERO_START_TERMINAL_OBSERVATION.json')},'original_attempt_and_GPU_charges_preserved':True,'no_science_credit':True})
 s['next_action']='CPU prove NT1 clock identity dispatch, then new counted disposable engineering case; preserve failed raw and costs.'
 atomic_json(R/'research/autonomy/state.json',s);print('sealed exact terminal startup; original failure preserved')

if __name__=='__main__':
 (seal if '--seal' in sys.argv else inspect)(sys.argv[1])
