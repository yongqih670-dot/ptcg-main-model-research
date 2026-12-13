"""Freeze the new PF1 runtime delta and its two actual GPU difference jobs."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
BASE=ROOT/'research/autonomy/activations/PF1-prediction-input-20261118'
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
def main():
    sp=ROOT/'research/autonomy/state.json';s=read_json(sp);h=s['forward_phases']['PF1'];assert not s['active_run_id'] and read_json(ROOT/h['CPU_initialization']['path'])['accepted']
    inherited=read_json(ROOT/s['forward_phases']['HS2']['prediction_storage_profile']['path']);profile={**inherited,'authority':h['authority'],'allowed_cases':['PF1_GPU_difference','PF1_train','PF1_evaluation'],'scope':'Only explicitly authorized PF1 no-search prediction residual engineering/training/evaluation; original roots/numeric ceilings/reserves unchanged'}
    import hashlib
    profile['authority_canonical_sha256']=hashlib.sha256(json.dumps(read_json(ROOT/h['authority']['path']),sort_keys=True,separators=(',',':')).encode()).hexdigest()
    path=BASE/'STORAGE_PROFILE.json';assert not path.exists();atomic_json(path,profile);h['prediction_storage_profile']=ref(path);h['engine_manifest_binding']=ref(BASE/'ENGINE_MANIFEST_HDD4.json')
    names=['ptcg_lab/pf1_policy.py','ptcg_lab/pf1_features.py','ptcg_lab/pf1_checkpoint.py','scripts/pf1_train_worker.py','scripts/pf1_hdd4.py','scripts/pf1_job.py','scripts/pf1_recovery.py','ptcg_lab/tr17_rl_core.py','ptcg_lab/tr17_collector.py','ptcg_lab/tr17_sampling.py','ptcg_lab/tr17_policy_extensions.py','ptcg_lab/hs2_gpu_control.py','scripts/hs1_prediction_worker.py','scripts/pb2_hdd4_artifact_job.py','scripts/hs1_prediction_recovery.py','scripts/ptcg_ssh_transfer.py']
    h['source_hashes']=[ref(ROOT/n) for n in names];h['jobs']={}
    for arm in ('S3','S4'):h['jobs']['profile_'+arm]={'arm':arm,'role':'engineering','ticket_seconds':1800,'return_reserve_seconds':600,'output_folder':(BASE/('GPU-difference-'+arm)).relative_to(ROOT).as_posix(),'expected_growth_bytes':2*2**30,'target_effective_unique':163840}
    h.update(status='GPU_difference_pending',next_action='Run serial actual new S3/S4 cached-readout full-BO3 GPU PPO and two-cold-point differences; reuse prior environment/native/base-math/archive evidence; then fixed science from original zero heads')
    s.update(current_phase='PF1_GPU_DIFFERENCE',next_action=h['next_action'],updated_at=utcnow());atomic_json(sp,s);latest=read_json(ROOT/'research/autonomy/latest-continuation.json');latest.update(at=utcnow(),PF1=h,current_phase=s['current_phase'],next_action=h['next_action']);atomic_json(ROOT/'research/autonomy/latest-continuation.json',latest);atomic_json(BASE/'RUNTIME_DELTA_FROZEN.json',{'at':utcnow(),'sources':h['source_hashes'],'CPU_initialization':h['CPU_initialization'],'engineering_jobs':h['jobs'],'old_native_environment_and_fullmath_evidence_reused':True,'scientific_admission':False});print(json.dumps({'next_jobs':list(h['jobs']),'runtime_source_files':len(h['source_hashes'])}),flush=True)
if __name__=='__main__':main()
