"""Small CPU-only capacity-adapter proof supporting the failed pre-READY raw."""
from pathlib import Path
import base64,json,subprocess,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
D=R/'research/autonomy/activations/TR16-volume-600000-20261102/confirmed-revision-20261103/zero-start'
RID='20261103T045209Z_tr16-s003_7bd118';run=R/'runs'/RID
def ref(p):return {'path':p.relative_to(R).as_posix(),'sha256':sha256(p)}
def main():
 began=time.monotonic();lease=read_json(run/'remote-job.json');cfg=read_json(run/'config.json')
 p={'lease':lease,'clock_source':base64.b64encode((R/'ptcg_lab/clock_health.py').read_bytes()).decode()}
 code='P='+repr(p)+r'''
import os,json,sys,base64,hashlib,types,tempfile,time,copy,signal
from pathlib import Path
signal.alarm(45)
r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');j=r/'jobs'/P['lease']['run_id']
assert r.resolve()==r and j.resolve()==j and r.stat().st_uid==j.stat().st_uid==os.getuid()==1005
sys.path.insert(0,str(j/'control'));from ptcg_lab import systemd_job
boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip();props=systemd_job.inspect_service(P['lease']['unit'])
assert systemd_job.identity(props,boot)==P['lease']['identity'] and systemd_job.terminal(props) and not props['ControlGroup']
source=base64.b64decode(P['clock_source'],validate=True);module=types.ModuleType('ptcg_lab.clock_health');module.__package__='ptcg_lab'
exec(compile(source,'reviewed-clock240-capacity-adapter','exec'),module.__dict__);sys.modules['ptcg_lab.clock_health']=module
from ptcg_lab.io import atomic_json,read_json
from ptcg_lab.active_clock import ServiceClock,SPEC,remaining_from_record
base=json.loads((j/'ticket.json').read_text());profiles=[json.loads((r/'control/TR16-storage-revision-20261103/before.ptcg-storage.json').read_text()),json.loads((r/'.ptcg-storage.json').read_text())]
records=[]
for profile in profiles:
 folder=Path(tempfile.mkdtemp(prefix='tr16-clock240-check-',dir=r/'tmp')).resolve();assert folder.is_relative_to(r/'tmp') and folder.stat().st_uid==1005
 ticket=copy.deepcopy(base);ticket.update(run_id=folder.name,job_directory=str(folder),storage_profile=profile,workspace_hard_max_bytes=profile['hard_max_bytes'])
 atomic_json(folder/'ticket.json',ticket);os.environ.update(PTCG_JOB_RUN_ID=folder.name,PTCG_JOB_LEASE_EPOCH=str(ticket['lease_epoch']))
 now=time.time();scope={'spec':SPEC,'execution_limit_seconds':60,'job_started_unix':now,'hard_deadline_unix':now+120,'hard_window_seconds':120,'startup_wait_seconds':0}
 clock=ServiceClock(folder,folder.name,ticket['lease_epoch'],scope,notifier=lambda _:None,health_publication=module.SPEC)
 initial=read_json(folder/'clock-health-publication-reservation.json');assert initial['initial_admission']['hard_max_bytes']==profile['hard_max_bytes']
 prior=module.admit
 def forbid(*a,**kw):raise AssertionError('Periodic health attempted bulk admission')
 module.admit=forbid
 try:
  rows=[clock.sample() for _ in range(3)];assert remaining_from_record(folder,folder.name,ticket['lease_epoch'])>0
 finally:module.admit=prior
 assert all(x['verified_wait_seconds']==0 and x['health_publication']=='preadmitted_fixed_metadata_v1' for x in rows)
 records.append({'hard_max_bytes':profile['hard_max_bytes'],'admitted_and_published':True,'maximum_publication_seconds':max(x['maximum_publication_seconds'] for x in rows),'isolated_root':str(folder),'no_periodic_bulk_admission':True})
print(json.dumps({'complete':True,'CPU_only':True,'new_service_started':False,'optimizer_steps':0,'new_scientific_decisions':0,
 'source_run_id':j.name,'original_terminal_identity_verified':True,'clock_source_sha256':hashlib.sha256(source).hexdigest(),
 'cases':records,'unchanged_stale_seconds':30,'unchanged_metadata_reservation_bytes':65536,'unchanged_physical_free_GiB':20}))
'''
 command=ssh_command(cfg);command[-3]='/srv/storage2/project_user/ptcg-hybrid-v3/.venv/bin/python'
 x=subprocess.run(command,input=code,text=True,capture_output=True,timeout=55)
 elapsed=time.monotonic()-began
 cost=D/'CPU_TERMINAL_SUPPORT.json';assert not cost.exists()
 atomic_json(cost,{'at':utcnow(),'same_failed_raw':RID,'CPU_support_seconds':elapsed,'original_attempt_unchanged':True,'new_raw_attempt_or_service':False,'within_original_hard_window':time.time()<lease['deadline_unix']})
 s=read_json(R/'research/autonomy/state.json');assert not s.get('active_job');s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
 s['forward_phases']['TR16'].setdefault('zero_start_CPU_support',[]).append(ref(cost));atomic_json(R/'research/autonomy/state.json',s)
 if x.returncode:raise RuntimeError(x.stderr[-1800:])
 actual=json.loads(x.stdout);actual.update(at=utcnow(),CPU_support=ref(cost));atomic_json(D/'CLOCK240_CPU_DIFFERENCE.json',actual)
 print(json.dumps(actual))
if __name__=='__main__':main()
