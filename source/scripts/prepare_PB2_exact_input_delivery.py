"""Bundle only the exact new static files of a frozen C/D configuration."""
from pathlib import Path
import argparse,copy,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.pb2_server import input_objects,missing_cached_input_uploads
from ptcg_lab.pb2_input_bundle import build
from scripts.pb2_main_registration import register
from scripts.freeze_PB2_main_scheme import ref


def main():
    began=time.monotonic();p=argparse.ArgumentParser();p.add_argument('--role',choices=['C','D'],required=True);a=p.parse_args()
    sp=ROOT/'research/autonomy/state.json';s=read_json(sp);ph=s['forward_phases']['PB2'];assert not s.get('active_job') and not s.get('active_run_id')
    original=ph['prepared_PPO_engineering'][a.role];c=copy.deepcopy(read_json(ROOT/original['path']))
    assert c['engineering_only'] and c['PB2_fork_input']==ph['arms'][a.role]['initial_CPU_origin'] and not ph['arms'][a.role].get('positive_optimizer_state_exists')
    if a.role=='D' and ph['PPO_arm_difference_acceptance'].get('C'):
        accepted=read_json(ROOT/ph['PPO_arm_difference_acceptance']['C']['path']);source=ROOT/'runs'/accepted['actual_GPU_source_run_id']
        c['PB2_input_capsule']={'run_id':source.name,'manifest_sha256':sha256(source/'remote-training-manifest.json')}
        prior=read_json(source/'config.json').get('PB2_input_capsule')
        if prior:
            prior_path=ROOT/'runs'/prior['run_id']/'remote-training-manifest.json';assert sha256(prior_path)==prior['manifest_sha256']
            covered={row['path']:row for row in read_json(prior_path)['file_map']}
            if all(covered.get(row['path'])==row for row in read_json(source/'remote-training-manifest.json')['file_map']):c['PB2_input_capsule']=prior
    originals,_,_,_=input_objects(ROOT,ROOT,c);fork=c['PB2_fork_input'];originals[fork['sha256']]=ROOT/fork['path']
    rows=[{'file':key+'.blob','sha256':key,'bytes':path.stat().st_size,'expanded_bytes':0} for key,path in originals.items()]
    missing=missing_cached_input_uploads(ROOT,rows,c['PB2_input_capsule']);needed={v['sha256']:originals[v['sha256']] for v in missing}
    count=1
    while (ROOT/('configs/pb2-'+a.role+'-native-PPO-acceptance-'+str(count).zfill(3)+'.json')).exists():count+=1
    folder=ROOT/'research/autonomy/activations/PB2-coverage-20261111'/('exact-'+a.role+'-inputs-'+str(count).zfill(3));folder.mkdir(exist_ok=False)
    built=build(needed,folder/'shards');spec={**built,'shards':[{k:v for k,v in row.items() if k!='local_path'} for row in built['shards']]}
    assert {v['sha256']:v['bytes'] for v in missing}=={v['sha256']:v['bytes'] for v in spec['original_files']}
    delivery=folder/'DELIVERY.json';atomic_json(delivery,{'spec':spec,'local_shards':[{'path':Path(v['local_path']).relative_to(ROOT).as_posix(),'sha256':v['sha256'],'bytes':v['bytes']} for v in built['shards']],
        'original_configuration':original,'unchanged_original_CPU_origin':fork,'unchanged_training_template':{'path':c['training_config_template'],'sha256':c['training_config_template_sha256']},'static_input_transport_only':True})
    c['PB2_input_bundle_delivery']=ref(delivery);cp=ROOT/('configs/pb2-'+a.role+'-native-PPO-acceptance-'+str(count).zfill(3)+'.json');register(cp,c)
    from ptcg_lab.pb2_scope import validate_stage
    from ptcg_lab.shared_server_safety import validate_shared_server_job
    validate_stage(ROOT,c,read_json(ROOT/'research/autonomy/policy.json'),s,False,False);validate_shared_server_job(ROOT,c,s)
    ph['prepared_PPO_engineering'][a.role]=ref(cp);ph['last_prepared_config']=ref(cp)
    cost=time.monotonic()-began+2;fee=folder/'CPU_ACCOUNTING.json';atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'new_raw':0,'new_optimizer_steps':0,'unchanged_math_native_models_RNG_and_opponents':True})
    s['budget_used']['cpu_job_wall_hours']+=cost/3600;ph['support_CPU_receipts'].append(ref(fee));ph['CPU_seconds_charged']=(s['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600;s['updated_at']=utcnow();atomic_json(sp,s)
    print({'config':ref(cp),'actual_missing_files':len(missing),'actual_missing_bytes':sum(v['bytes'] for v in missing),'input_shards':len(spec['shards']),'new_GPU_work':0},flush=True)


if __name__=='__main__':main()
