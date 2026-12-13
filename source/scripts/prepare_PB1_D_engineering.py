"""Create D's independent PPO origin only from the sealed real full BC endpoint."""
from pathlib import Path
import copy,hashlib,json,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from scripts.prepare_PB1_auxiliary_stage import ref
from scripts.prepare_PB1_main_stage import register

def main():
    began=time.monotonic();sp=ROOT/'research/autonomy/state.json';state=read_json(sp);ph=state['forward_phases']['PB1']
    if state.get('active_job') or state.get('active_run_id'):raise ValueError('Idle sole controller only')
    if len(ph['engineering_run_ids'])>=ph['raw_limits']['engineering']:raise ValueError('A directly confirmed engineering slot is required; no automatic cap amendment')
    bc=ph['arms']['BC'];arm=ph['arms'].setdefault('D',{'initial_CPU_origin':None,'latest_scientific_source':None,'positive_optimizer_state_exists':False})
    if not bc.get('training_finished') or arm.get('initial_CPU_origin'):raise ValueError('Actual finished BC960 and first D origin only')
    sealref=bc['latest_state_seal'];seal=read_json(ROOT/sealref['path'])
    if sha256(ROOT/sealref['path'])!=sealref['sha256'] or seal['actual_complete_training_BO3']!=960:
        raise ValueError('Only the original complete fixed full-pass main BC endpoint')
    ar=bc['latest_full_archive_audit'];proof=read_json(ROOT/ar['path'])
    if sha256(ROOT/ar['path'])!=ar['sha256'] or not proof['complete']:raise ValueError('Latest full BC archive proof changed')
    catalog=read_json((ROOT/ar['path']).parent/'verified-archive-catalog.json')
    from ptcg_lab.pb1_parent import original_object,from_sealed_supervised
    objects={r['sha256']:r for r in catalog['objects']};point=proof['latest_point']
    value={**original_object(ROOT,objects[point['model']['object']['sha256']]),**original_object(ROOT,objects[point['tail']['sha256']])}
    value.pop('v2_reference_map')
    protocol=read_json(ROOT/ph['main_science_protocol']['path']);export=bc['exported_endpoint']
    originconfig={'sealed_BC_endpoint':sealref,'supervised_dataset_manifest':seal['supervised_dataset_manifest'],
        'bundle_path':export['bundle_path'],'ppo':protocol['ppo'],'PPO_seed':protocol['PPO_seed']}
    folder=ROOT/'research/autonomy/activations/PB1-public-replay-20261109/D-original-BC960-PPO-origin';folder.mkdir(exist_ok=False)
    fork=from_sealed_supervised(ROOT,folder,originconfig,value)
    cr=read_json(ROOT/ph['PPO_arm_difference_acceptance']['C']['path']);source=ROOT/'runs'/cr['actual_GPU_source_run_id']
    c=read_json(source/'config.json');training=read_json(ROOT/c['training_config_template'])
    training.update(PB1_arm='D',bundle_path=export['bundle_path'],parent_model_sha256=seal['exported_model_sha256'])
    tp=folder/'training-D-native-positive-cut.json';atomic_json(tp,training)
    c.update(PB1_arm='D',PB1_learning_role='D',PB1_fork_input=fork,framework_v3_manifest=ph['current_runtime_candidate'],
        reserved_future_bytes=768*2**20,
        training_config_template=tp.relative_to(ROOT).as_posix(),training_config_template_sha256=sha256(tp),
        PB1_input_capsule={'run_id':source.name,'manifest_sha256':sha256(source/'remote-training-manifest.json')},
        local_archive_sources=catalog['objects'],PB1_sealed_main_BC_origin=sealref,
        primary_change='D real native disposable PPO cut from the original scientific BC960 actor and fresh equal PPO Adam/seed; no engineering weights adopted')
    # The inherited full actor bundle is new; the mixed-input transport hashes
    # every new file and each cached old policy independently.
    path=ROOT/'configs/pb1-D-native-PPO-acceptance-001.json';register(path,c)
    arm['initial_CPU_origin']=fork
    from ptcg_lab.pb1_scope import validate_stage
    validate_stage(ROOT,c,read_json(ROOT/'research/autonomy/policy.json'),state,False,False)
    cost=time.monotonic()-began+2;fee=folder/'CPU_ACCOUNTING.json'
    atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'optimizer_steps':0,'new_raw':0,'original_BC_state_and_Adam_preserved':True})
    ph['CPU_seconds_charged']+=cost;ph['support_CPU_receipts'].append(ref(fee));state['budget_used']['cpu_job_wall_hours']+=cost/3600
    ph['last_prepared_config']=ref(path);state.update(updated_at=utcnow(),last_completed_action='Created D independent zero PPO origin from the real sealed BC960 endpoint; real D acceptance still pending')
    atomic_json(sp,state);print({'config':ref(path),'D_actual_origin':fork,'no_engineering_state_adopted':True})

if __name__=='__main__':main()
