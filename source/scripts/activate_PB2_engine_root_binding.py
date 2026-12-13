"""Rebind exact unchanged engine files to their accepted new absolute root."""
from pathlib import Path
import copy,hashlib,math,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from scripts.freeze_PB2_main_scheme import ref
from scripts.pb2_main_registration import register


def main():
    began=time.monotonic();sp=ROOT/'research/autonomy/state.json';s=read_json(sp);ph=s['forward_phases']['PB2'];assert not s.get('active_job') and not s.get('active_run_id')
    f=ROOT/'research/autonomy/activations/PB2-coverage-20261111/engine-root-forward-20261113';proof=read_json(f/'ACTUAL_ENGINE_PATH_ONLY_DIFFERENCE.json')
    assert proof['complete'] and proof['all_three_engine_file_SHA256_exact'] and proof['only_the_approved_root_path_prefix_changed']
    assert sha256(f/'HDD2_ENGINE_MANIFEST.json')==proof['old_manifest_sha256'] and sha256(f/'HDD4_ENGINE_MANIFEST.json')==proof['new_manifest_sha256']
    assert not ph['PPO_arm_difference_acceptance'] and not ph['scientific_training_admitted']
    old_runtime=ph['current_runtime_candidate'];bound=read_json(ROOT/old_runtime['path'])
    c=read_json(ROOT/ph['prepared_PPO_engineering']['C']['path'])
    from ptcg_lab.pb2_server import trial_source_files
    sources=trial_source_files(ROOT,ROOT,c);actual={name:hashlib.sha256(raw).hexdigest() for name,raw in sources.items()}
    changed=[name for name,old in bound['runtime_sources'].items() if actual[name]!=old]
    assert 'ptcg_lab/pb2_prepare.py' in changed and set(changed)<={'ptcg_lab/pb2_prepare.py','ptcg_lab/pb2_server.py'} and actual.keys()==bound['runtime_sources'].keys()
    runtime=f/'PB2_RUNTIME_ENGINE_HDD4.json';assert not runtime.exists();atomic_json(runtime,{**bound,'at':utcnow(),'runtime_sources':actual,'previous_runtime':old_runtime,'actual_engine_path_only_difference':ref(f/'ACTUAL_ENGINE_PATH_ONLY_DIFFERENCE.json'),'start_RPC_seconds_max':180,'no_job_net_deadline_extended':True})
    cache_source=ROOT/'runs'/Path(proof['source_failure']).name;cache={'run_id':cache_source.name,'manifest_sha256':sha256(cache_source/'remote-training-manifest.json')}
    assert not (cache_source/'remote-results/payload-config.json').exists() and read_json(cache_source/'remote-terminal.json')['service_properties']['ControlGroup']==''
    newconfigs={}
    for role in ['C','D']:
        prior=ph['prepared_PPO_engineering'][role];cfg=copy.deepcopy(read_json(ROOT/prior['path']));training=copy.deepcopy(read_json(ROOT/cfg['training_config_template']))
        training['engine_manifest_sha256']=proof['new_manifest_sha256'];tp=f/('training-'+role+'-native-cut.json');atomic_json(tp,training)
        cfg.update(framework_v3_manifest=ref(runtime),training_config_template=tp.relative_to(ROOT).as_posix(),training_config_template_sha256=sha256(tp),PB2_engine_root_rebinding=ref(f/'ACTUAL_ENGINE_PATH_ONLY_DIFFERENCE.json'))
        cfg.pop('PB2_input_bundle_delivery',None)
        if role=='C':cfg['PB2_input_capsule']=cache
        count=1
        while (ROOT/('configs/pb2-'+role+'-native-PPO-acceptance-'+str(count).zfill(3)+'.json')).exists():count+=1
        cp=ROOT/('configs/pb2-'+role+'-native-PPO-acceptance-'+str(count).zfill(3)+'.json');register(cp,cfg);newconfigs[role]=ref(cp)
        if role=='C':
            from ptcg_lab.pb2_server import input_objects,missing_cached_input_uploads
            originals,_,_,_=input_objects(ROOT,ROOT,cfg);fork=cfg['PB2_fork_input'];originals[fork['sha256']]=ROOT/fork['path']
            assert not missing_cached_input_uploads(ROOT,[{'sha256':key,'bytes':path.stat().st_size} for key,path in originals.items()],cache)
    oldcap=ph['raw_limits']['engineering'];ph['raw_limits']['engineering']=max(oldcap,len(ph['engineering_run_ids'])+math.ceil(1.3*2))
    ph['current_runtime_candidate']=ref(runtime);ph['prepared_PPO_engineering']=newconfigs;ph['last_prepared_config']=newconfigs['C']
    from ptcg_lab.pb2_scope import validate_stage
    from ptcg_lab.shared_server_safety import validate_shared_server_job
    for value in newconfigs.values():
        cfg=read_json(ROOT/value['path']);validate_stage(ROOT,cfg,read_json(ROOT/'research/autonomy/policy.json'),s,False,False);validate_shared_server_job(ROOT,cfg,s)
    cost=time.monotonic()-began+2+proof['CPU_seconds']+sum(read_json(p)['CPU_seconds'] for p in cache_source.glob('LIVE_OWNED_READONLY_*.json'))
    receipt=f/'FORWARD_ACTIVATED.json';assert not receipt.exists();atomic_json(receipt,{'at':utcnow(),'complete':True,'authority':ph['authority'],'path_only_engine_evidence':ref(f/'ACTUAL_ENGINE_PATH_ONLY_DIFFERENCE.json'),'previous_runtime':old_runtime,'new_runtime':ref(runtime),'changed_runtime_sources':changed,'new_configs':newconfigs,
        'old_engineering_cap':oldcap,'new_engineering_cap':ph['raw_limits']['engineering'],'already_used':len(ph['engineering_run_ids']),'measured_remaining_actual_cases':2,'margin_factor':1.3,
        'new_upload_bytes_for_C':0,'static_cache_is_not_a_checkpoint_or_engineering_weight_source':cache,'all_models_Adam_seeds_PPO_math_and_frozen_protocol_unchanged':True,'original_failures_and_costs_retained':True,'CPU_seconds':cost,'new_GPU_or_optimizer_steps':0})
    ph['budget_amendments'].append(ref(receipt));ph['support_CPU_receipts'].append(ref(receipt));s['budget_used']['cpu_job_wall_hours']+=cost/3600;ph['CPU_seconds_charged']=(s['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600;s.update(updated_at=utcnow(),last_completed_action='Actual unchanged three-file engine rebound to HDD4 manifest; exact new runtime/configs accepted locally; two real arm cases still required');atomic_json(sp,s)
    lp=ROOT/'research/autonomy/latest-continuation.json';l=read_json(lp);l.update(at=utcnow(),PB2=ph,budget_snapshot=s['budget_used'],next_action='C from original zero state with exact unchanged engine at new HDD4 root; D next, then frozen C/D science. Static uploaded bytes reused, no old failed case reset.');atomic_json(lp,l)
    print({'complete':True,'changed_sources':changed,'new_engine_sha256':proof['new_manifest_sha256'],'C_upload_bytes':0,'engineering_cap':ph['raw_limits']['engineering'],'configs':newconfigs},flush=True)


if __name__=='__main__':main()
