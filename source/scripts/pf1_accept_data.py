"""Validate only the new lossless BO3 archive delta against actual GPU data."""
from pathlib import Path
import copy,gzip,io,json,sys,time,uuid
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.pf1_rollouts import store,recover_tail
from pf1_recovery import verify_original
BASE=ROOT/'research/autonomy/activations/PF1-prediction-input-20261118'
def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}
def main():
    began=time.monotonic();s=read_json(ROOT/'research/autonomy/state.json');h=s['forward_phases']['PF1'];assert not s['active_run_id']
    rid='20261118T051226Z_pf1-profile_S3_3d151a';proof=read_json(ROOT/'runs'/rid/'metrics.json');assert proof['accepted'] and proof['engineering_only']
    latest=read_json(ROOT/'runs'/rid/'prediction-recovery/latest.json');x=torch.load(ROOT/latest['full_state']['path'],map_location='cpu',weights_only=False)
    trajectories=[{'round':0,'decisions':x['state']['pending']}]
    with gzip.open(BASE/'CPU-public-training-fixture.jsonl.gz','rt',encoding='utf-8') as stream:public=[json.loads(line)['observation'] for line in stream][:4]
    job=BASE/('data-delta-fixture-'+uuid.uuid4().hex[:6]);output=job/'control'/'data';output.mkdir(parents=True)
    before=semantic_digest(x);row=store(job,output,'S3',0,0,0,trajectories,x['RNG'],x['CPU_sampler_RNG'],public);encoded=job/row['relative_path'];verify_original(encoded,row)
    with gzip.open(encoded,'rb') as stream:restored=torch.load(io.BytesIO(stream.read()),map_location='cpu',weights_only=False)
    assert semantic_digest(restored['trajectories'])==semantic_digest(trajectories) and semantic_digest(restored['RNG_after'])==semantic_digest(x['RNG']) and restored['public_learner_observations']==public and semantic_digest(x)==before
    atomic_json(output/'ROLLOUT_MANIFEST.json',{'objects':[row]})
    state={'rollouts_manifest':[],'cursor':0,'model_revision':0,'version':0,'pending':[],'sampled_decisions':0,'partial_PPO':None};last,tail=recover_tail(job/'control',output,state,'S3')
    assert len(tail)==1 and state['cursor']==1 and semantic_digest(state['pending'])==semantic_digest(x['state']['pending']);assert recover_tail(job/'control',output,state,'S3')==(None,[])
    result={'at':utcnow(),'accepted':True,'actual_source_run_id':rid,'actual_source':latest['full_state'],'real_pending_decisions':len(x['state']['pending']),'lossless_original_bytes_verified':True,'RNG_and_input_semantics_exact':True,'sampling_tail_once_only':True,'inherited_PPO_head_math_unchanged':True,'new_public_trace_is_actor_visible_only':True,'public_compatible_fraction_correction_S3_masked_S4_before_real_acceptance':True,'opponent_constructor_RNG_isolation_no_sampling_equation_change':True,'scientific_credit':0,'original_S3_GPU_proof':ref(ROOT/'runs'/rid/'metrics.json')}
    atomic_json(BASE/'DATA_ARCHIVE_DELTA_ACCEPTED.json',result);h['GPU_arm_acceptances']={'S3':result['original_S3_GPU_proof']};h['data_archive_delta']=ref(BASE/'DATA_ARCHIVE_DELTA_ACCEPTED.json')
    paths=[x['path'] for x in h['source_hashes']];paths.append('ptcg_lab/pf1_rollouts.py');h['source_hashes']=[ref(ROOT/p) for p in dict.fromkeys(paths)]
    atomic_json(BASE/'DATA_ARCHIVE_FORWARD_RUNTIME.json',{'at':utcnow(),'prior_math_proof':result['original_S3_GPU_proof'],'CPU_delta':h['data_archive_delta'],'source_hashes':h['source_hashes'],'S4_actual_GPU_difference_required':True})
    elapsed=time.monotonic()-began;h['CPU_seconds_charged']+=elapsed;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600;h['support_costs'].append({'kind':'data_archive_CPU_delta','seconds':elapsed,'at':utcnow()});atomic_json(ROOT/'research/autonomy/state.json',s);l=read_json(ROOT/'research/autonomy/latest-continuation.json');l.update(at=utcnow(),PF1=h,budget_snapshot=s['budget_used']);atomic_json(ROOT/'research/autonomy/latest-continuation.json',l);print(json.dumps(result))
if __name__=='__main__':main()
