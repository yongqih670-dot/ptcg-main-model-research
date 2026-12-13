"""Use each original zero fork after both genuine PB2 arm cases pass."""
from pathlib import Path
import argparse,copy,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from scripts.pb2_main_registration import register
from scripts.freeze_PB2_main_scheme import ref


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--role',choices=['C','D'],required=True);a=parser.parse_args()
    sp=ROOT/'research/autonomy/state.json';s=read_json(sp);ph=s['forward_phases']['PB2'];role=a.role;arm=ph['arms'][role]
    assert not s.get('active_job') and not s.get('active_run_id') and ph['PPO_acceptance_complete'] and ph['scientific_training_admitted']
    assert not ph['role_run_ids'].get(role) and not arm.get('positive_optimizer_state_exists') and ph['arms']['BC']['training_finished']
    protocol=read_json(ROOT/ph['main_science_protocol']['path']);accepted=read_json(ROOT/ph['PPO_arm_difference_acceptance'][role]['path'])
    assert sha256(ROOT/ph['main_science_protocol']['path'])==ph['main_science_protocol']['sha256']
    assert sha256(ROOT/ph['PPO_arm_difference_acceptance'][role]['path'])==ph['PPO_arm_difference_acceptance'][role]['sha256']
    source=ROOT/'runs'/accepted['actual_GPU_source_run_id'];c=read_json(source/'config.json');assert c['PB2_fork_input']==arm['initial_CPU_origin']
    training=read_json(ROOT/c['training_config_template']);training.pop('PB2_engineering_case',None)
    training.update(PB2_native_acceptance=False,target_decisions=32768,seed=protocol['PPO_seed'],ppo=copy.deepcopy(protocol['ppo']))
    training['league'].pop('engineering_probe_opponent_id',None);training['league'].pop('disposable_engineering_probe',None)
    panel=read_json(ROOT/ph['frozen_PPO_opponents']['path']);assert training['league']['fixed_opponents']==panel['opponents']
    folder=ROOT/'research/autonomy/activations/PB2-coverage-20261111'/('original-'+role+'-PPO-science');folder.mkdir(exist_ok=False)
    tp=folder/'training-frozen-PPO.json';atomic_json(tp,training);c.pop('PB2_engineering_case',None)
    c.update(PB2_role=role,PB2_learning_role=role,PB2_arm=role,engineering_only=False,target_decisions=32768,training_wall_seconds=28800,
             PB2_science_protocol=ph['main_science_protocol'],PB2_acceptance_bundle=ph['real_difference_acceptance'],framework_v3_manifest=ph['current_runtime_candidate'],
             training_config_template=tp.relative_to(ROOT).as_posix(),training_config_template_sha256=sha256(tp),PB2_fork_input=arm['initial_CPU_origin'],
             PB2_input_capsule={'run_id':source.name,'manifest_sha256':sha256(source/'remote-training-manifest.json')},
             local_archive_sources=read_json(source/'postflight'/source.name/'verified-archive-catalog.json')['objects'],reserved_future_bytes=4*2**30,
             primary_change='Original '+role+' independent zero PPO state to fixed32768 effective unique against identical frozen opponents; full-game original PPO and fresh equal Adam/seed',
             success_criteria='Full successful first-epoch unique coverage to the fixed endpoint; exact model/Adam/all RNG/partial pending, two reliable<=800s points, full original ACKs and real cold closure. No checkpoint selection or test access.')
    cp=ROOT/('configs/pb2-'+role+'-PPO-science-001.json');register(cp,c)
    from ptcg_lab.pb2_scope import validate_stage
    from ptcg_lab.shared_server_safety import validate_shared_server_job
    validate_stage(ROOT,c,read_json(ROOT/'research/autonomy/policy.json'),s,True,False);validate_shared_server_job(ROOT,c,s)
    ph['last_prepared_config']=ref(cp);s.update(updated_at=utcnow(),last_completed_action='Prepared original '+role+' zero-state scientific PPO; no engineering positive weights adopted');atomic_json(sp,s)
    print({'config':ref(cp),'role':role,'target':32768,'engineering_state_adopted':False},flush=True)


if __name__=='__main__':main()
