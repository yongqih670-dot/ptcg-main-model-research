"""Register only the frozen original C/D scientific PPO starts after both gates."""
from pathlib import Path
import argparse,copy,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from scripts.prepare_PB1_main_stage import register
from scripts.prepare_PB1_auxiliary_stage import ref
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--role',choices=['C','D'],required=True)
    parser.add_argument('--prepare-only-proposal',action='store_true',help='Prepare concrete original inputs after both real gates; never admit a new raw or change any cap')
    a=parser.parse_args()
    sp=ROOT/'research/autonomy/state.json';state=read_json(sp);ph=state['forward_phases']['PB1']
    if state.get('active_job') or state.get('active_run_id'):raise ValueError('Idle sole controller only')
    role=a.role;arm=ph['arms'][role]
    if (not ph['PPO_acceptance_complete'] or not ph['scientific_training_admitted']
            or not ph['arms']['BC']['training_finished'] or ph['role_run_ids'].get(role)
            or arm.get('positive_optimizer_state_exists')):
        raise ValueError('Both actual gates and first original scientific same-role start required')
    proto_ref=ph['main_science_protocol'];protocol=read_json(ROOT/proto_ref['path'])
    if sha256(ROOT/proto_ref['path'])!=proto_ref['sha256']:raise ValueError('Frozen endpoints changed')
    accepted_ref=ph['PPO_arm_difference_acceptance'][role];accepted=read_json(ROOT/accepted_ref['path'])
    if sha256(ROOT/accepted_ref['path'])!=accepted_ref['sha256']:raise ValueError('Actual arm proof changed')
    from ptcg_lab.pb1_framework import validate_report
    validate_report(accepted,role)
    source=ROOT/'runs'/accepted['actual_GPU_source_run_id'];config=read_json(source/'config.json')
    if config['PB1_fork_input']!=arm['initial_CPU_origin']:raise ValueError('Engineering states cannot become a science origin')
    training=read_json(ROOT/config['training_config_template'])
    training.pop('PB1_engineering_case',None)
    training.update(PB1_native_acceptance=False,target_decisions=protocol['PPO_effective_unique_decisions_per_arm'],
        seed=protocol['PPO_seed'],ppo=copy.deepcopy(protocol['ppo']))
    panel=read_json(ROOT/ph['frozen_PPO_opponents']['path'])
    if training['league']['fixed_opponents']!=panel['opponents']:raise ValueError('No arm-specific opponent or weight changes')
    folder=ROOT/f'research/autonomy/activations/PB1-public-replay-20261109/{role}-PPO-science-origin';folder.mkdir(exist_ok=False)
    tp=folder/'training-frozen-PPO.json';atomic_json(tp,training)
    config.pop('PB1_engineering_case',None)
    config.update(PB1_role=role,PB1_learning_role=role,PB1_arm=role,engineering_only=False,
        training_wall_seconds=28800,target_decisions=training['target_decisions'],
        framework_v3_manifest=ph['current_runtime_candidate'],PB1_science_protocol=proto_ref,
        PB1_acceptance_bundle=ph['real_difference_acceptance'],training_config_template=tp.relative_to(ROOT).as_posix(),
        training_config_template_sha256=sha256(tp),PB1_fork_input=arm['initial_CPU_origin'],
        reserved_future_bytes=protocol['future_C_D_per_job_reserved_growth_bytes'],inline_archive_postflight=True,
        PB1_input_capsule={'run_id':source.name,'manifest_sha256':sha256(source/'remote-training-manifest.json')},
        local_archive_sources=read_json(source/'postflight'/source.name/'verified-archive-catalog.json')['objects'],
        primary_change=f'Original independent {role} zero-PPO origin to fixed nominal8192 effective unique decisions against the same frozen five-policy/deck distribution',
        success_criteria='Genuine successful first-epoch unique coverage; full BO3/PPO/Adam/RNG and <=800s reliable points; frozen numerical gates, full original ACKs and exact cold restore; no sample extension or model selection')
    cp=ROOT/f'configs/pb1-{role}-PPO-science-001.json';register(cp,config)
    from ptcg_lab.pb1_scope import validate_stage,validate
    if a.prepare_only_proposal:
        validate(ROOT,config,state)
        proposal=folder/'PROPOSAL_ONLY_NOT_ADMITTED.json'
        atomic_json(proposal,{'at':utcnow(),'config':ref(cp),'role':role,
            'actual_original_zero_origin':arm['initial_CPU_origin'],'both_actual_arm_gates':ph['real_difference_acceptance'],
            'training_raw_cap_unchanged':ph['raw_limits']['training'],'already_used':len(ph['training_run_ids']),
            'new_raw_or_optimizer_steps':0,'normal_runtime_budget_and_raw_admission_still_required':True})
        ph.setdefault('prepared_PPO_science_proposals',{})[role]=ref(proposal)
    else:
        validate_stage(ROOT,config,read_json(ROOT/'research/autonomy/policy.json'),state,True,False)
    ph['last_prepared_config']=ref(cp);state.update(updated_at=utcnow(),last_completed_action=('Prepared a concrete unlaunched quota proposal for ' if a.prepare_only_proposal else 'Registered original independent ')+role+' frozen PPO science; original inputs and gates unchanged')
    atomic_json(sp,state);print({'config':ref(cp),'role':role,'proposal_only_not_admitted':a.prepare_only_proposal,'nominal_effective_unique_target':training['target_decisions'],'original_zero_origin':arm['initial_CPU_origin']})
if __name__=='__main__':main()
