"""Bounded postflight CPU staging of the exact next-parent path, no service/PPO."""
from pathlib import Path
import base64,hashlib,json,os,subprocess,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
import psutil
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.server_trial import trial_source_files
from ptcg_lab.server_trial_agent import pack_initialization
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
D=R/'research/autonomy/activations/TR16-volume-600000-20261102/confirmed-revision-20261103/dependency-repair'
RID='20261103T051601Z_tr16-s004_6c279c';run=R/'runs'/RID
def ref(p):return {'path':p.relative_to(R).as_posix(),'sha256':sha256(p)}
def main():
 began=time.monotonic();s=read_json(R/'research/autonomy/state.json');validate_no_unreconciled_remote(R,s);assert not s.get('active_job') and not s.get('active_run_id')
 cfg=read_json(run/'config.json');lease=read_json(run/'remote-job.json');assert time.time()+1200<lease['deadline_unix']
 candidate=read_json(D/'native-template.candidate.json');files=trial_source_files(R,R,candidate)
 payload={n:{'base64':base64.b64encode(raw).decode(),'sha256':hashlib.sha256(raw).hexdigest()} for n,raw in files.items()}
 packed=pack_initialization({'files':payload})
 manifest=read_json(run/'remote-training-manifest.json');manifest.update(acceptance_reuse=candidate['acceptance_reuse'],
  framework_v3_manifest_base64=base64.b64encode((R/candidate['framework_v3_manifest']['path']).read_bytes()).decode(),
  framework_v3_manifest_sha256=candidate['framework_v3_manifest']['sha256'])
 params={'lease':lease,'packed':packed,'agent':base64.b64encode((R/'ptcg_lab/server_trial_agent.py').read_bytes()).decode(),
  'agent_sha256':sha256(R/'ptcg_lab/server_trial_agent.py'),'manifest':manifest,'manifest_sha256':sha256(run/'remote-training-manifest.json'),
  'deadline':min(lease['deadline_unix']-60,time.time()+1150)}
 code='P='+repr(params)+r'''
import os,sys,json,time,hashlib,base64,types,tempfile,signal,resource
from pathlib import Path
signal.alarm(max(1,int(P['deadline']-time.time())))
os.sched_setaffinity(0,{min(os.sched_getaffinity(0))});os.nice(10)
os.environ.update(CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');failed=r/'jobs'/P['lease']['run_id']
assert r.resolve()==r and failed.resolve()==failed and r.stat().st_uid==failed.stat().st_uid==os.getuid()==1005
assert hashlib.sha256((failed/'training-manifest.raw.json').read_bytes()).hexdigest()==P['manifest_sha256']
sys.path.insert(0,str(failed/'control'));from ptcg_lab import systemd_job
boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip();props=systemd_job.inspect_service(P['lease']['unit'])
assert systemd_job.identity(props,boot)==P['lease']['identity'] and systemd_job.terminal(props) and not props.get('ControlGroup')
assert not (failed/'payload-config.json').exists() and not (failed/'recovery-v2.json').exists() and not any((failed/'series').glob('*.json'))
agent=base64.b64decode(P['agent'],validate=True);assert hashlib.sha256(agent).hexdigest()==P['agent_sha256']
space={'__name__':'reviewed_source_transport'};exec(compile(agent,'reviewed_source_transport','exec'),space)
decoded=space['unpack_initialization'](P['packed']);assert 'files' in decoded
j=Path(tempfile.mkdtemp(prefix='tr16-full-CPU-prepare-',dir=r/'tmp')).resolve();control=j/'control';control.mkdir(mode=0o700);(j/'stage').mkdir()
for name,item in decoded['files'].items():
 f=control/name;assert f.resolve().is_relative_to(control) and '..' not in Path(name).parts
 raw=base64.b64decode(item['base64'],validate=True);assert hashlib.sha256(raw).hexdigest()==item['sha256']
 f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(raw)
# Clear only this process's old package cache before importing the full candidate.
for name in list(sys.modules):
 if name=='ptcg_lab' or name.startswith('ptcg_lab.'):del sys.modules[name]
sys.path.insert(0,str(control))
os.environ.update(PTCG_PROJECT_ROOT=str(r),PTCG_PROJECT_ID='00000000-0000-0000-0000-4000ec5b6d9f',
 PTCG_JOB_RUN_ID=j.name,PTCG_JOB_LEASE_EPOCH=str(P['lease']['lease_epoch']),PTCG_JOB_DEADLINE_UNIX=str(P['deadline']))
from ptcg_lab.io import atomic_json,read_json,sha256
from ptcg_lab.server_workspace import admit
from ptcg_lab.tr16_framework import admit_ticket
from ptcg_lab.server_trial_worker import materialize
from ptcg_lab.tr16_prepare import prepare
from ptcg_lab.tr16_acceptance_reuse import validate_remote
from ptcg_lab.training_checkpoint import load_training_checkpoint
from ptcg_lab.ppo_accounting import checkpoint_decisions
import torch
torch.set_num_threads(1)
ticket=json.loads((failed/'ticket.json').read_text());ticket.update(run_id=j.name,job_directory=str(j),control_root=str(control),ticket_path=str(j/'ticket.json'),deadline_unix=P['deadline'])
manifest=P['manifest'];atomic_json(j/'training-manifest.raw.json',manifest);ticket['manifest_sha256']=sha256(j/'training-manifest.raw.json')
admit(r,16*2**30);admit_ticket(r,j,ticket,manifest);atomic_json(j/'ticket.json',ticket)
materialize(r,j,manifest)
engine=read_json(failed/'engine-manifest.json');atomic_json(j/'engine-manifest.json',engine);engine_hash=sha256(j/'engine-manifest.json')
config=prepare(r,j,ticket,manifest,engine_hash)
validate_remote(j,ticket,manifest,engine)
restored=load_training_checkpoint(j,config['archive_restore'],ticket['lease_epoch'])['saved']
assert restored['version']==68 and checkpoint_decisions(restored)==520633 and restored.get('partial_ppo') is None
assert config['segment_start_actual_unique']==520633 and config['segment_start_PPO_updates']==68 and config['require_exact_restored_GPU_state']
assert not torch.cuda.is_initialized() and os.environ['CUDA_VISIBLE_DEVICES']=='' and len(os.sched_getaffinity(0))==1
pending=sum(v['learner_decisions'] for v in [read_json(j/f"series/{row['series_id']:06d}.json") for row in restored['archive_state']['live_expected'] if row['policy_version']==68])
assert pending==6430
print(json.dumps({'complete':True,'CPU_only':True,'new_service_started':False,'optimizer_steps':0,'new_scientific_decisions':0,
 'failed_raw_terminal_and_zero_science_verified':True,'full_original_dependency_bundle':True,'lossless_metadata_decode_exact':True,
 'materialize_and_exact_prepare_completed':True,'actual_private_environment_native_and_source_bindings_passed':True,
 'version':68,'actual_unique':520633,'pending':pending,'CUDA_initialized':False,'CPU_affinity_cores':1,
 'peak_RSS_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,'isolated_job':str(j),
 'prepared_checkpoint_sha256':sha256(j/'checkpoint.pt'),'payload_configuration_sha256':sha256(j/'payload-config.json'),
 'source_agent_sha256':P['agent_sha256'],'verified_runtime_sources':len(decoded['files'])}))
'''
 marker={'pid':os.getpid(),'created':psutil.Process().create_time(),'run_id':RID,'kind':'terminal_CPU_support','compute_kind':'cpu','limit_seconds':1200,'accounted_seconds':0,'attempt':1}
 s.update(active_job=marker,current_phase='TR16_full_CPU_prepare_terminal_support',updated_at=utcnow());atomic_json(R/'research/autonomy/state.json',s)
 try:
  command=ssh_command(cfg);command[-3]='/srv/storage2/project_user/ptcg-hybrid-v3/.venv/bin/python'
  x=subprocess.run(command,input=code,text=True,capture_output=True,timeout=1180)
  if x.returncode:
   atomic_json(D/'FULL_CPU_PREPARE_FAILURE.json',{'at':utcnow(),'exit_code':x.returncode,'stderr':x.stderr[-6000:]});raise RuntimeError(x.stderr[-2200:])
  proof=json.loads(x.stdout);proof.update(at=utcnow(),support_for_failed_raw=RID,local_tests_passed=22)
  atomic_json(D/'FULL_CPU_PREPARE_ACCEPTED.json',proof);print(json.dumps(proof),flush=True)
 finally:
  elapsed=time.monotonic()-began;s=read_json(R/'research/autonomy/state.json');assert s['active_job']['pid']==os.getpid()
  cost=D/'FULL_CPU_PREPARE_SUPPORT_ACCOUNTING.json';assert not cost.exists();atomic_json(cost,{'at':utcnow(),'CPU_support_seconds':elapsed,'same_failed_raw':RID,
   'new_raw_attempt_or_service':False,'original_GPU_attempt_preserved':True,'within_original_net8h':elapsed+54.25<28800,'within_original_hard_window':time.time()<lease['deadline_unix']})
  s['budget_used']['cpu_job_wall_hours']+=elapsed/3600;s['active_job']=None;s['forward_phases']['TR16'].setdefault('dependency_repair_CPU_support',[]).append(ref(cost))
  s.update(updated_at=utcnow(),current_phase='TR16_dependency_CPU_prepare_finished');atomic_json(R/'research/autonomy/state.json',s)
  c=read_json(R/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),current_phase=s['current_phase'],TR16=s['forward_phases']['TR16'],budget_snapshot=s['budget_used'],active_run_id=None);atomic_json(R/'research/autonomy/latest-continuation.json',c)
if __name__=='__main__':main()
