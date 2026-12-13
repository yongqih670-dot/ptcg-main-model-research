"""Register raw11 from the original zero C fork, reusing only immutable inputs."""
from pathlib import Path
import hashlib,json,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
def main():
    began=time.monotonic();sp=ROOT/'research/autonomy/state.json';state=read_json(sp);ph=state['forward_phases']['PB1']
    if state.get('active_job') or state.get('active_run_id') or len(ph['engineering_run_ids'])!=10:raise ValueError('Raw11 only, idle original controller')
    prior=ROOT/'runs/20261110T054609Z_pb1-C-native-PPO-001_da6179'
    ap=prior/'postflight'/prior.name/'metrics.json';a=read_json(ap)
    if not a['complete'] or a['actual_unique'] or a['positive_optimizer_evidence']:raise ValueError('Original case must remain a failed zero, not acceptance')
    runtime=ph['current_runtime_candidate']
    if not runtime['path'].endswith('PB1-runtime-candidate-010.json'):raise ValueError('CPU checked forward runtime010 required')
    config=read_json(prior/'config.json')
    if config['PB1_fork_input']!=ph['arms']['C']['initial_CPU_origin']:raise ValueError('Original independent C fork only')
    catalog=read_json(ap.parent/'verified-archive-catalog.json')
    if not catalog['all_full_raw_and_encoded_SHA256_verified']:raise ValueError('All reused original bytes need full hashes')
    config.update(framework_v3_manifest=runtime,PB1_input_capsule={'run_id':prior.name,'manifest_sha256':sha256(prior/'remote-training-manifest.json')},
        local_archive_sources=catalog['objects'],primary_change='Original C zero fork real native PPO cut; full-hash immutable inputs reused after the preserved zero-input closing-reserve failure')
    from ptcg_lab.pb1_server import input_objects,missing_cached_input_uploads
    originals,_,_,_=input_objects(ROOT,ROOT,config)
    files=[{'sha256':d,'bytes':p.stat().st_size} for d,p in originals.items()]
    if missing_cached_input_uploads(ROOT,files,config['PB1_input_capsule']):raise ValueError('Every exact C input should already be staged')
    path=ROOT/'configs/pb1-C-native-PPO-acceptance-002.json'
    if path.exists():
        if read_json(path)!=config:raise ValueError('Never replace an immutable registered configuration')
    else:atomic_json(path,config)
    rp=ROOT/'research/autonomy/PB1-approved-configurations.json';registry=read_json(rp)
    digest=hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    registry['configs'][digest]={**ref(path),'role':'engineering','registered_C_native_positive_cut':True,'original_zero_failure_fully_verified':ref(ap)}
    atomic_json(rp,registry)
    from ptcg_lab.pb1_scope import validate_stage
    from ptcg_lab.shared_server_safety import validate_shared_server_job
    validate_stage(ROOT,config,read_json(ROOT/'research/autonomy/policy.json'),state,False,False);validate_shared_server_job(ROOT,config,state)
    cost=time.monotonic()-began+6;fee=ROOT/'research/autonomy/activations/PB1-public-replay-20261109/input-cache-forward-20261110-002/C_PREPARATION_CPU.json'
    atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'input_upload_bytes':0,'original_fork_not_engineering_state':True,'new_raw':0,
        'includes_prior_failed_local_prepare_conservative_seconds':4,'failures':['Local checker passed SHA-keyed dictionary instead of upload rows','Preflight used research=True for an engineering case; no raw or GPU started']})
    ph['support_CPU_receipts'].append(ref(fee));ph['CPU_seconds_charged']+=cost;state['budget_used']['cpu_job_wall_hours']+=cost/3600
    ph['last_prepared_config']=ref(path);state.update(updated_at=utcnow(),last_completed_action='Registered C raw11 original-zero positive cut, no duplicate input upload and no acceptance claimed')
    atomic_json(sp,state);print({'config':ref(path),'input_upload_bytes':0,'engineering_ordinal':11})
if __name__=='__main__':main()
