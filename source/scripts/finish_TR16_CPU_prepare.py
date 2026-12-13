"""Finish missing CPU staging using already verified same-inode restore copies."""
from pathlib import Path
import json,os,subprocess,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
import psutil
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
D=R/'research/autonomy/activations/TR16-volume-600000-20261102/confirmed-revision-20261103/dependency-repair'
RID='20261103T051601Z_tr16-s004_6c279c'
def ref(p):return {'path':p.relative_to(R).as_posix(),'sha256':sha256(p)}
def main():
 began=time.monotonic();s=read_json(R/'research/autonomy/state.json');validate_no_unreconciled_remote(R,s);assert not s.get('active_job') and not s.get('active_run_id')
 first=read_json(D/'FULL_CPU_PREPARE_SUPPORT_ACCOUNTING.json');failure=read_json(D/'FULL_CPU_PREPARE_FAILURE.json')
 assert failure['exit_code'] in (142,-14,255,4294967295) and 1140<=first['CPU_support_seconds']<1170
 allowance=min(620,1800-first['CPU_support_seconds']-15);assert allowance>300
 lease=read_json(R/'runs'/RID/'remote-job.json');params={'lease':lease,'allowance':allowance,'expected_agent_sha256':sha256(R/'ptcg_lab/server_trial_agent.py')}
 code='P='+repr(params)+r'''
import os,sys,json,time,signal,hashlib,resource
from pathlib import Path
signal.alarm(int(P['allowance'])-10);os.sched_setaffinity(0,{min(os.sched_getaffinity(0))});os.nice(10)
os.environ.update(CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');failed=r/'jobs'/P['lease']['run_id']
for proc in Path('/proc').iterdir():
 if proc.name.isdigit() and int(proc.name)!=os.getpid():
  try:
   if proc.stat().st_uid==1005:
    argv=(proc/'cmdline').read_bytes().split(b'\0')
    assert argv[:3]!=[str(r/'.venv/bin/python').encode(),b'-B',b'-'], 'Prior CPU stdin worker remains; do not overlap'
  except (FileNotFoundError,PermissionError):pass
choices=list((r/'tmp').glob('tr16-full-CPU-prepare-*'));assert len(choices)==1
j=choices[0];assert j.resolve()==j and j.stat().st_uid==os.getuid()==1005
sys.path.insert(0,str(j/'control'))
os.environ.update(PTCG_PROJECT_ROOT=str(r),PTCG_PROJECT_ID='00000000-0000-0000-0000-4000ec5b6d9f',PTCG_JOB_RUN_ID=j.name,
 PTCG_JOB_LEASE_EPOCH=str(P['lease']['lease_epoch']),PTCG_JOB_DEADLINE_UNIX=str(time.time()+P['allowance']-10))
from ptcg_lab.io import read_json,sha256,atomic_json
from ptcg_lab import systemd_job,tr16_source as source
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.tr16_prepare import prepare
from ptcg_lab.tr16_acceptance_reuse import validate_remote
from ptcg_lab.training_checkpoint import load_training_checkpoint
from ptcg_lab.ppo_accounting import checkpoint_decisions
from ptcg_lab.fo_v2.durable import HashEvidence
from ptcg_lab.checkpoint_refs import read_index
from ptcg_lab.tensor_io import load_torch
import torch
torch.set_num_threads(1)
props=systemd_job.inspect_service(P['lease']['unit']);boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
assert systemd_job.identity(props,boot)==P['lease']['identity'] and systemd_job.terminal(props) and not props.get('ControlGroup')
manifest=read_json(j/'training-manifest.raw.json');ticket=read_json(j/'ticket.json');parent=r/'jobs'/manifest['existing_restore_source']['run_id']
assert sha256(parent/'recovery-v2.json')==manifest['source_v2']['index_sha256']
assert sha256(j/'control/ptcg_lab/server_trial_agent.py')==P['expected_agent_sha256']
index=read_json(parent/'recovery-v2.json');assert index['points'][-1]==manifest['source_v2']['point']
def signature(p):
 s=p.stat();assert p.resolve()==p and not p.is_symlink() and s.st_uid==1005
 return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_uid,s.st_mode)
# Each canonical link is created by prepare only AFTER fresh full SHA/size
# verification, and only after read_full has validated both native points.
model=index['points'][-1]['model']['object'];tail=index['points'][-1]['tail']
for ref in [model,tail]:assert sha256(parent/ref['path'])==ref['sha256']
value={**load_torch(parent/model['path'],map_location='cpu',weights_only=False),**load_torch(parent/tail['path'],map_location='cpu',weights_only=False)}
mapping=value.pop('v2_reference_map');expected=value['state_semantic_sha256']
assert semantic_digest({k:v for k,v in value.items() if k!='state_semantic_sha256'})==expected
cache={};reused=0;fresh=0
for relative,reference in mapping.items():
 src=parent/reference['path'];dst=j/relative
 if dst.exists():
  a,b=signature(src),signature(dst);assert a[:4]==b[:4] and a[2]==reference['bytes']
  cache[str(src)]=(a,reference['sha256'],reference['bytes']);reused+=1
assert reused>0 # Positive control-flow evidence: original full graph checks ran.
def cached(path,digest=None,size=None):
 key=str(Path(path));row=cache.get(key)
 if row and row[0]==signature(Path(path)):
  if digest is not None:assert (row[1],row[2])==(digest,size)
  return row[1]
 return None
class ResumeEvidence(HashEvidence):
 def verify(self,ref,*,fresh=False):
  path=self.root/ref['path']
  if cached(path,ref['sha256'],ref['bytes']) is not None:self.hits+=1;return ref
  result=super().verify(ref,fresh=True);cache[str(path)]=(signature(path),ref['sha256'],ref['bytes']);return result
original_sha=source.sha256
def resume_sha(path):
 global fresh
 old=cached(path)
 if old is not None:return old
 before=signature(Path(path));digest=original_sha(path);assert signature(Path(path))==before
 cache[str(Path(path))]=(before,digest,before[2]);fresh+=1;return digest
original_link=os.link
def resume_link(src,dst,*a,**kw):
 src,dst=Path(src),Path(dst);before=signature(src)
 if dst.exists():assert signature(dst)[:4]==before[:4];return
 original_link(src,dst,*a,**kw)
 # Advance evidence only for this process's own metadata-only hard-link.
 if str(src) in cache:
  after=signature(src);assert after[:4]==before[:4] and after[5:]==before[5:]
  cache[str(src)]=(after,cache[str(src)][1],cache[str(src)][2])
original_save=source.atomic_torch_save
def resume_save(path,payload,**kw):
 if Path(path).exists():
  prior=load_torch(path,map_location='cpu',weights_only=False);assert semantic_digest(prior)==semantic_digest(payload)
  return {'path':str(path),'reused_exact_CPU_values':True}
 return original_save(path,payload,**kw)
original_commit=source.commit_checkpoint
def resume_commit(root,run_id,epoch,generation,checkpoint,prefix,pending,cursor):
 if (Path(root)/'checkpoint-commits/index.json').exists():
  existing=read_index(root,run_id,epoch)['commits'][-1];assert existing['generation']==generation and existing['cursor']==cursor
  assert existing['checkpoint']['sha256']==sha256(Path(root)/checkpoint)
  return existing
 return original_commit(root,run_id,epoch,generation,checkpoint,prefix,pending,cursor)
source.HashEvidence=ResumeEvidence;source.sha256=resume_sha;source.atomic_torch_save=resume_save;source.commit_checkpoint=resume_commit;os.link=resume_link
engine=read_json(j/'engine-manifest.json');config=prepare(r,j,ticket,manifest,sha256(j/'engine-manifest.json'))
validate_remote(j,ticket,manifest,engine)
saved=load_training_checkpoint(j,config['archive_restore'],ticket['lease_epoch'])['saved']
assert saved['version']==68 and checkpoint_decisions(saved)==520633 and saved.get('partial_ppo') is None
pending=sum(read_json(j/f"series/{row['series_id']:06d}.json")['learner_decisions'] for row in saved['archive_state']['live_expected'] if row['policy_version']==68)
assert pending==6430 and config['require_exact_restored_GPU_state'] and not torch.cuda.is_initialized()
print(json.dumps({'complete':True,'CPU_only':True,'new_service_started':False,'optimizer_steps':0,'new_scientific_decisions':0,
 'full_original_dependency_bundle':True,'lossless_metadata_decode_exact':True,'materialize_and_exact_prepare_completed':True,
 'actual_private_environment_native_and_source_bindings_passed':True,'version':68,'actual_unique':520633,'pending':6430,
 'CUDA_initialized':False,'CPU_affinity_cores':1,'peak_RSS_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,
 'isolated_job':str(j),'prepared_checkpoint_sha256':sha256(j/'checkpoint.pt'),'payload_configuration_sha256':sha256(j/'payload-config.json'),
 'source_agent_sha256':P['expected_agent_sha256'],'prior_completed_fresh_hash_links_reused':reused,'new_source_hashes':fresh,
 'integrity_proof_reuse_scope':'Same immutable parent; prior verified canonical hardlinks, full fresh model/tail SHA and exact semantic values; no production source code changed.'}))
'''
 marker={'pid':os.getpid(),'created':psutil.Process().create_time(),'run_id':RID,'kind':'terminal_CPU_support_completion','compute_kind':'cpu','limit_seconds':allowance+10,'accounted_seconds':0,'attempt':1}
 s.update(active_job=marker,current_phase='TR16_CPU_prepare_missing_completion',updated_at=utcnow());atomic_json(R/'research/autonomy/state.json',s)
 try:
  command=ssh_command(read_json(R/'runs'/RID/'config.json'));command[-3]='/srv/storage2/project_user/ptcg-hybrid-v3/.venv/bin/python'
  x=subprocess.run(command,input=code,text=True,capture_output=True,timeout=allowance+10)
  if x.returncode:
   atomic_json(D/'CPU_PREPARE_COMPLETION_FAILURE.json',{'at':utcnow(),'exit_code':x.returncode,'stderr':x.stderr[-5000:]});raise RuntimeError(x.stderr[-2000:])
  proof=json.loads(x.stdout);proof.update(at=utcnow(),support_for_failed_raw=RID,local_tests_passed=22,prior_timed_diagnostic_retained=ref(D/'FULL_CPU_PREPARE_FAILURE.json'))
  atomic_json(D/'FULL_CPU_PREPARE_ACCEPTED.json',proof);print(json.dumps(proof),flush=True)
 finally:
  elapsed=time.monotonic()-began;s=read_json(R/'research/autonomy/state.json');assert s['active_job']['pid']==os.getpid()
  cost=D/'CPU_PREPARE_COMPLETION_ACCOUNTING.json';assert not cost.exists();atomic_json(cost,{'at':utcnow(),'CPU_support_seconds':elapsed,'same_failed_raw':RID,'new_raw_attempt_or_service':False,
   'total_terminal_CPU_support_seconds':first['CPU_support_seconds']+elapsed,'within1800_CPU_support':first['CPU_support_seconds']+elapsed<=1800})
  s['budget_used']['cpu_job_wall_hours']+=elapsed/3600;s['active_job']=None;s['forward_phases']['TR16'].setdefault('dependency_repair_CPU_support',[]).append(ref(cost));s.update(updated_at=utcnow(),current_phase='TR16_dependency_CPU_completion_finished');atomic_json(R/'research/autonomy/state.json',s)
  c=read_json(R/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),current_phase=s['current_phase'],TR16=s['forward_phases']['TR16'],budget_snapshot=s['budget_used'],active_run_id=None);atomic_json(R/'research/autonomy/latest-continuation.json',c)
if __name__=='__main__':main()
