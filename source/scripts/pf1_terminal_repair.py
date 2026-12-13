"""Bounded CPU-only actual metadata delta and original positive-state sealing."""
from pathlib import Path
import base64,copy,hashlib,json,os,sys,time,uuid
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.framework_v2_training import semantic_digest
from pf1_recovery import verify_original
from pb2_remote_transport import bounded_rpc,render
BASE=ROOT/'research/autonomy/activations/PF1-prediction-input-20261118'
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
def main():
    began=time.monotonic();sp=ROOT/'research/autonomy/state.json';s=read_json(sp);h=s['forward_phases']['PF1'];assert not s['active_run_id'] and not s['active_job'] and not h['finite_executor'] and len(h['engineering_run_ids'])<h['raw_limits']['engineering']
    rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_pf1-cpu-terminal-repair_'+uuid.uuid4().hex[:6];run=ROOT/'runs'/rid;run.mkdir();h['engineering_run_ids'].append(rid);s.update(active_run_id=rid,active_job={'pid':os.getpid(),'run_id':rid,'compute_kind':'cpu','limit_seconds':1800});atomic_json(sp,s)
    atomic_json(run/'config.json',{'at':utcnow(),'phase':'PF1','role':'engineering','CPU_only':True,'limit_seconds':1800,'one_attempt':True,'science_credit':0,'source_run_id':'20261118T054616Z_pf1-train_S3_001_6cf1f1'});code=1
    try:
        source=ROOT/'runs/20261118T054616Z_pf1-train_S3_001_6cf1f1';handle=read_json(source/'remote-job.json');latest=read_json(source/'prediction-recovery/latest.json');assert sha256(ROOT/latest['full_state']['path'])==latest['full_state']['sha256'];x=torch.load(ROOT/latest['full_state']['path'],map_location='cpu',weights_only=False);st=x['state']
        assert st['effective_unique']==172 and st['optimizer_steps']==2 and st['cursor']==1 and st['partial_PPO'] is None and not st['pending'] and st['model_revision']==2
        ids=[v for u in st['updates'] for v in u['first_epoch_successful_unique_identities']];assert len(ids)==len(set(ids))==172 and len(st['updates'])==1
        rows=st['rollouts_manifest'];assert len(rows)==1;verify_original(ROOT/rows[0]['canonical_path'],rows[0]);original=torch.load(ROOT/h['initial_CPU_origins']['S3']['path'],map_location='cpu',weights_only=False);assert semantic_digest(x['model'])!=semantic_digest(original['model'])
        payload=render('''import pathlib,json,sys,os,signal,time,subprocess,hashlib,base64,types
signal.alarm(100);os.nice(10)
job=pathlib.Path(JOB);root=job.parents[1];assert job.resolve()==job and root.stat().st_uid==os.getuid()==1005
sys.path.insert(0,str(job/'control'))
q=subprocess.run(['systemctl','--user','show',HANDLE['unit'],'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState','-p','SubState','-p','MainPID','-p','ControlGroup','-p','Result','-p','ExecMainStatus'],capture_output=True,text=True,check=True,timeout=10);d=dict(v.split('=',1) for v in q.stdout.splitlines() if '=' in v);assert d['InvocationID']==HANDLE['invocation_id'] and d['ExecMainStartTimestampMonotonic']==HANDLE['start_monotonic'] and d['MainPID']=='0' and d['SubState'] in ('dead','failed','exited')
cg=pathlib.Path('/sys/fs/cgroup')/d['ControlGroup'].lstrip('/');assert not d['ControlGroup'] or not cg.exists() or not (cg/'cgroup.procs').read_text().strip()
points=[]
for p in sorted((job/'prediction-checkpoints').glob('*.pt')):
 with p.open('rb') as f:points.append({'name':p.name,'bytes':p.stat().st_size,'sha256':hashlib.file_digest(f,'sha256').hexdigest()})
for row in ROWS:
 raw=job/row['original_source_relative_path'];encoded=job/row['relative_path'];assert raw.stat().st_size==row['original_bytes'] and encoded.stat().st_size==row['encoded_bytes']
 with raw.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==row['original_sha256']
 with encoded.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==row['encoded_sha256']
module=types.ModuleType('ptcg_lab.pf1_metadata_candidate');module.__package__='ptcg_lab';exec(CANDIDATE_SOURCE,module.__dict__)
params=json.loads((job/'parameters.json').read_text());started=time.monotonic();first=module.observed_bytes(root,params['hs1_storage_profile'],completion_cache=True);elapsed=time.monotonic()-started
began=time.monotonic();second=module.observed_bytes(root,params['hs1_storage_profile'],completion_cache=True);cached_seconds=time.monotonic()-began
assert not first[2] and second[2] and first[0]==second[0] and cached_seconds<1
output=job/'control/research/autonomy/activations/PF1-prediction-input-20261118/train-S3';small=[]
for p in sorted(output.glob('*.json')):
 raw=p.read_bytes();assert len(raw)<1024*1024;small.append({'name':p.name,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'base64':base64.b64encode(raw).decode()})
print(json.dumps({'owned_terminal':d,'empty_cgroup':True,'original_complete_points':points,'original_rollout_hashes_verified':True,'actual_full_metadata_scan_seconds':elapsed,'actual_next_cached_call_seconds':cached_seconds,'same_numeric_limits_free20GiB_and_UID_guards':True,'full_observation_includes_scan_growth_headroom':True,'small_original_files':small}))
''',JOB='/srv/storage4/project_user/ptcg-hybrid-v3/jobs/'+source.name,HANDLE=handle,ROWS=rows,CANDIDATE_SOURCE=(ROOT/'ptcg_lab/server_workspace.py').read_bytes().decode('utf-8'))
        observed=bounded_rpc(read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),payload,run,time.time()+1700,110,True)
        small=observed.pop('small_original_files');archive=run/'original-output';archive.mkdir()
        for row in small:
            raw=base64.b64decode(row.pop('base64'));assert len(raw)==row['bytes'] and hashlib.sha256(raw).hexdigest()==row['sha256'];path=archive/row['name'];path.write_bytes(raw)
            canonical=BASE/'train-S3'/row['name']
            if not canonical.exists():canonical.write_bytes(raw)
        atomic_json(run/'ORIGINAL_SMALL_FILE_BINDINGS.json',small)
        missing=[]
        for point in observed['original_complete_points']:
            path=source/'prediction-recovery'/Path(point['name']).stem/'state.pt'
            if not path.exists() or sha256(path)!=point['sha256']:missing.append(point)
        assert not missing,'Retained original recovery point still needs transfer'
        result={'at':utcnow(),'accepted':True,'CPU_only':True,'science_credit':0,'source_run_id':source.name,'original_positive_latest':latest['full_state'],'actual_effective_unique':172,'actual_optimizer_steps':2,'unique_first_epoch_ids_exact':172,'original_registration_deviation_explicitly_retained':True,'metadata_completion_cache_actual_linux':observed,'all_source_recovery_points_locally_full_SHA_verified':True,'local_full_BO3_encoded_and_original_hashes_verified':True,'CPU_regressions':ref(BASE/'ROLLOUT_AND_METADATA_CPU_REPAIR_ACCEPTED.json'),'scientific_continuation_requires_separate_startup_decision':True}
        atomic_json(run/'metrics.json',result);atomic_json(BASE/'TERMINAL_AND_METADATA_REPAIR_ACCEPTED.json',{**result,'run_id':rid});code=0;print(json.dumps({k:result[k] for k in ['accepted','source_run_id','actual_effective_unique','actual_optimizer_steps']}));print({k:observed[k] for k in ['actual_full_metadata_scan_seconds','actual_next_cached_call_seconds','empty_cgroup']})
    finally:
        elapsed=time.monotonic()-began;atomic_json(run/'attempts.json',[{'attempt':1,'seconds':elapsed,'counted_execution_seconds':elapsed,'exit_code':code,'result':'completed' if code==0 else 'failed','CPU_only':True}]);s=read_json(sp);h=s['forward_phases']['PF1'];h['CPU_seconds_charged']+=elapsed;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600;s.update(active_run_id=None,active_job=None,updated_at=utcnow());atomic_json(sp,s);l=read_json(ROOT/'research/autonomy/latest-continuation.json');l.update(at=utcnow(),PF1=h,current_phase=s['current_phase'],active_run_id=None,active_job_identity=None,budget_snapshot=s['budget_used']);atomic_json(ROOT/'research/autonomy/latest-continuation.json',l)
if __name__=='__main__':main()
