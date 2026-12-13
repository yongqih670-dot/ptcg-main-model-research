"""Recover the original complete unoptimized BO3 beyond latest full point."""
from pathlib import Path
import base64,copy,json,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.pf1_rollouts import recover_tail
from pb2_remote_transport import bounded_rpc,render
from pf1_recovery import callback
BASE=ROOT/'research/autonomy/activations/PF1-prediction-input-20261118'
def main():
    began=time.monotonic();source=ROOT/'runs/20261118T054616Z_pf1-train_S3_001_6cf1f1';config=read_json(ROOT/'configs/pb2-opponent-bc-science-012.json');handle=read_json(source/'remote-job.json');latest=read_json(source/'prediction-recovery/latest.json');deadline=time.time()+1500
    folder=BASE/'terminal-tail-recovery-20261118T0731';folder.mkdir(exist_ok=False)
    for p in [BASE/'train-S3/ROLLOUT_MANIFEST.json',source/'ROLLOUT_ARCHIVE_PROGRESS.json']:
        if p.exists():(folder/(p.name+'.before.bin')).write_bytes(p.read_bytes())
    job='/srv/storage4/project_user/ptcg-hybrid-v3/jobs/'+source.name
    code=render('''import pathlib,json,subprocess,base64,hashlib
job=pathlib.Path(JOB);h=HANDLE
q=subprocess.run(['systemctl','--user','show',h['unit'],'-p','InvocationID','-p','MainPID','-p','SubState'],capture_output=True,text=True,check=True,timeout=10);d=dict(v.split('=',1) for v in q.stdout.splitlines() if '=' in v);assert d['InvocationID']==h['invocation_id'] and d['MainPID']=='0' and d['SubState'] in ('failed','dead','exited')
output=job/'control/research/autonomy/activations/PF1-prediction-input-20261118/train-S3';manifest=json.loads((output/'ROLLOUT_MANIFEST.json').read_text());small=[]
for p in sorted(output.glob('series-*.json')):
 raw=p.read_bytes();small.append({'name':p.name,'sha256':hashlib.sha256(raw).hexdigest(),'base64':base64.b64encode(raw).decode()})
print(json.dumps({'manifest':manifest,'small':small,'owned_terminal':d}))
''',JOB=job,HANDLE=handle)
    def rpc(code,timeout=45,retry_safe=False):return bounded_rpc(config,code,folder,deadline,timeout,retry_safe)
    observed=rpc(code,35,True);atomic_json(folder/'ORIGINAL_REMOTE_MANIFEST.json',observed['manifest']);assert len(observed['manifest']['objects'])==2
    binding=latest['checkpoint_bundle']['descriptor']['binding'];receive=callback(config,source,binding,deadline)
    receive({'progress':{'checkpoint_bundle':latest['checkpoint_bundle'],'rollout_objects':observed['manifest']['objects']}},job,handle,rpc)
    for row in observed['small']:
        import hashlib
        raw=base64.b64decode(row['base64']);assert hashlib.sha256(raw).hexdigest()==row['sha256'];path=BASE/'train-S3'/row['name']
        if path.exists():assert sha256(path)==row['sha256']
        else:path.write_bytes(raw)
    point=torch.load(ROOT/latest['full_state']['path'],map_location='cpu',weights_only=False);state=copy.deepcopy(point['state']);last,tail=recover_tail(ROOT,BASE/'train-S3',state,'S3')
    assert len(tail)==1 and tail[0]['series_id']==1 and len(state['pending'])==201 and state['cursor']==2 and state['effective_unique']==172 and state['optimizer_steps']==2
    assert recover_tail(ROOT,BASE/'train-S3',state,'S3')==(None,[])
    result={'at':utcnow(),'accepted':True,'source_run_id':source.name,'unchanged_latest_positive_state':latest['full_state'],'tail_objects':tail,'original_and_encoded_bytes_fully_verified':True,'actual_tail_complete_unoptimized_decisions':201,'post_adoption_cursor':2,'post_adoption_effective_unique_unchanged':172,'post_adoption_optimizer_steps_unchanged':2,'latest_tail_CPU_sampler_and_all_RNG_available':True,'no_repeated_completed_BO3_or_optimizer_steps':True,'no_new_GPU_or_science':True,'source_terminal':observed['owned_terminal'],'control_only_fixes':['Do not trust mutable output files as immutable cached input aliases','Allocate next case label past failed registered setup raws']};atomic_json(folder/'TAIL_ARCHIVE_AND_ADOPTION_ACCEPTED.json',result)
    s=read_json(ROOT/'research/autonomy/state.json');h=s['forward_phases']['PF1'];assert not s['active_run_id'];h['original_complete_tail_recovered']={'path':(folder/'TAIL_ARCHIVE_AND_ADOPTION_ACCEPTED.json').relative_to(ROOT).as_posix(),'sha256':sha256(folder/'TAIL_ARCHIVE_AND_ADOPTION_ACCEPTED.json')};elapsed=time.monotonic()-began;h['CPU_seconds_charged']+=elapsed;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600;h['support_costs'].append({'at':utcnow(),'kind':'original_raw_terminal_tail_and_mutable_cache_repair','seconds':elapsed,'new_science_credit':0});h['arms']['S3']['counted_GPU_seconds']+=36.45299999997951;h['arms']['S3']['failed_zero_update_setup_run_ids']=['20261118T072805Z_pf1-train_S3_002_6f8451']
    old=h['source_hashes'];current=[{'path':r['path'],'sha256':sha256(ROOT/r['path'])} for r in old];changed=[x['path'] for x,y in zip(current,old) if x!=y];assert set(changed)=={'scripts/pf1_hdd4.py','scripts/pf1_sequence.py'}
    atomic_json(folder/'CONTROL_ONLY_FORWARD_BINDING.json',{'at':utcnow(),'changed_files':changed,'all_PPO_model_feature_and_loss_bytes_unchanged':True,'previous_repair':h['execution_repair'],'current_source_hashes':current});h['source_hashes']=current;atomic_json(ROOT/'research/autonomy/state.json',s);l=read_json(ROOT/'research/autonomy/latest-continuation.json');l.update(at=utcnow(),PF1=h,active_run_id=None,active_job_identity=None,budget_snapshot=s['budget_used']);atomic_json(ROOT/'research/autonomy/latest-continuation.json',l);print(json.dumps(result))
if __name__=='__main__':main()
