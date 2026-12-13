"""Freeze only the auxiliary opponent stage after actual joint acceptance."""
from pathlib import Path
import copy
import hashlib
import json
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow


def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}


def freeze_spec(spec):
    result=copy.deepcopy(spec)
    folder=ROOT/result['path']
    result['files']={p.relative_to(folder).as_posix():sha256(p) for p in sorted(folder.rglob('*'))
                     if p.is_file() and p.suffix!='.pyc' and '__pycache__' not in p.parts}
    from ptcg_lab.pb1_data_contract import deck_digest
    deck=list(map(int,(folder/'deck.csv').read_text(encoding='utf-8-sig').split()))
    if len(deck)!=60:raise ValueError('Concrete sixty-card policy required')
    result['exact_deck_sha256']=deck_digest(deck)
    return result


def register(path,config):
    if path.exists():raise FileExistsError('Immutable config')
    atomic_json(path,config)
    registry_path=ROOT/'research/autonomy/PB1-approved-configurations.json'
    registry=read_json(registry_path)
    key=hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    registry['configs'][key]={**ref(path),'role':config['PB1_role'],'staged_auxiliary_only':True}
    atomic_json(registry_path,registry)


def main():
    state_path=ROOT/'research/autonomy/state.json'
    state=read_json(state_path)
    phase=state['forward_phases']['PB1']
    if state.get('active_run_id') or state.get('active_job'):raise ValueError('Idle sole controller only')
    accepted=phase['supervised_difference_acceptance']
    from ptcg_lab.pb1_framework import validate_report
    report=validate_report(read_json(ROOT/accepted['path']),'OPPONENT_BC')
    if report['framework_v3_manifest_sha256']!=phase['current_runtime_candidate']['sha256']:raise ValueError('Actual accepted runtime differs')
    base=ROOT/'research/autonomy/activations/PB1-public-replay-20261109'
    folder=base/'auxiliary-stage-20261110'
    folder.mkdir(exist_ok=False)
    (folder/'state.before.bin').write_bytes(state_path.read_bytes())
    dataset_ref=phase['compiled_supervised_datasets']['OPPONENT_BC']
    dataset=read_json(ROOT/dataset_ref['path'])
    template=read_json(base/'training-joint-supervised-engineering-002.json')
    training=copy.deepcopy(template)
    training.update(PB1_arm='OPPONENT_BC',bundle_path='agents/learned/pb1-native-candidate-27d93fec-v2',seed=2026110903,
        supervised_dataset_manifest={'path':'inputs/PB1-OPPONENT-BC-full-dataset.json','sha256':dataset_ref['sha256']},
        BC_stop_after_training_BO3=len(dataset['train_groups']),
        BC_validation_episode_ids=[g['episode_id'] for g in dataset['validation_groups']])
    training_path=folder/'training-OPPONENT_BC-full102.json'
    atomic_json(training_path,training)
    old=read_json(ROOT/'configs/pb1-cpu-native-deck-probe-002.json')
    own_cells=[c for c in old['matchups'] if '27d93fec' in c['candidate']['id']]
    if len(own_cells)!=3:raise ValueError('Reuse exactly the three originally verified native opponent policies')
    cells=[]
    for cell in own_cells:
        opponent=freeze_spec(cell['reference'])
        own=freeze_spec(cell['candidate'])
        cells.append({'cell_id':'OPPONENT_BC_parent__'+opponent['id'],'candidate_id':'OPPONENT_BC_parent',
            'opponent_id':opponent['id'],'archetype':opponent.get('archetype',{'pb1-dhelmise-rule':'dhelmise'}.get(opponent['id'],opponent['id'])),
            'candidate':own,'reference':opponent,'series_count':20,'overlaps_PPO_training_opponents':None})
    panel_path=folder/'FROZEN_AUXILIARY_NATIVE_PANEL.json'
    atomic_json(panel_path,{'at':utcnow(),'opponents':[c['reference'] for c in cells],
        'before_and_after_same_policy_plus_deck_panel':True,'BO3_per_opponent':20,'seats_per_opponent':[10,10],
        'total_BO3_per_model':60,'descriptive_only_small_native_panel':True})
    protocol_path=folder/'AUXILIARY_ONLY_SCIENCE_PROTOCOL.json'
    protocol={'at':utcnow(),'schema':'PB1_staged_auxiliary_opponent_protocol_v1','scope':'Only fixed102 auxiliary BC and its before/after60BO3 native checks; main BC and C/D science remain blocked',
        'authority':phase['authority'],'execution_protocol':phase['protocol'],'ppo':training['ppo'],
        'BC_settings':{'OPPONENT_BC':training['bc'],'BC':template['bc']},
        'BC_seeds':{'OPPONENT_BC':2026110903,'BC':2026110902},
        'BC_stop_points':{'OPPONENT_BC':[102],'BC':[]},
        'BC_validation_episode_ids':{'OPPONENT_BC':training['BC_validation_episode_ids'],'BC':[]},
        'supervised_dataset_manifests':phase['compiled_supervised_datasets'],
        'PPO_seed':2026110901,'PPO_effective_unique_decisions_per_arm':None,
        'evaluation_cases':{'auxiliary_before':{'BO3':60,'fixed_cells':[{k:c[k] for k in ('cell_id','candidate_id','opponent_id','series_count')} for c in cells]},
                            'auxiliary_after':{'BO3':60,'same_opponents_and_seats':ref(panel_path)}},
        'auxiliary_panel':ref(panel_path),'own_deck':training['bundle_path'],'one_pass_all102_frozen_groups_no_selection':True,
        'actual_qualified_training_BO3':102,'actual_qualified_validation_BO3':53,
        'validation_is_teacher_forcing_not_strength':True,'no_test_replays_opened':True,
        'all_old_failures_fees_and_final_reserves_preserved':True,'PPO_native_environment_seed_not_exposed_no_paired_replay_claim':True}
    atomic_json(protocol_path,protocol)
    phase['frozen_science_protocol']=ref(protocol_path)
    phase['auxiliary_panel']=ref(panel_path)
    phase['supervised_training_admitted']=True
    phase['scientific_training_admitted']=False
    phase['PPO_acceptance_complete']=False
    phase['status']='science'
    config=read_json(ROOT/'configs/pb1-joint-supervised-gpu-acceptance-005.json')
    config.update(PB1_role='OPPONENT_BC',PB1_learning_role='OPPONENT_BC',PB1_arm='OPPONENT_BC',engineering_only=False,
        training_wall_seconds=28800,PB1_science_protocol=ref(protocol_path),PB1_acceptance_bundle=accepted,
        training_config_template=training_path.relative_to(ROOT).as_posix(),training_config_template_sha256=sha256(training_path),
        PB1_fork_input=phase['arms']['OPPONENT_BC']['initial_CPU_origin'],
        PB1_supervised_dataset_local=dataset_ref,PB1_supervised_source_map=phase['compiled_supervised_source_maps']['OPPONENT_BC'],
        reserved_future_bytes=4*2**30,inline_archive_postflight=True,
        primary_change='Fixed102 whole BO3 auxiliary Kangaskhan BC, all qualified teacher outcomes retained; original full B zero origin, zero PPO credit',
        success_criteria='Complete fixed pass and same-model validation; every input numeric gate, full original ACKs and latest exact cold state; no checkpoint selection')
    for key in ['PB1_input_capsule','PB1_combined_supervised_procedure_acceptance','PB1_failed_archive_transport_reuse_only','prelaunch_metadata_transport_revision']:
        config.pop(key,None)
    register(ROOT/'configs/pb1-opponent-bc-science-001.json',config)
    eval_config={'job_kind':'evaluation','forward_phase':'PB1','PB1_role':'evaluation',
        'PB1_authorization':phase['authority'],'PB1_protocol':phase['protocol'],'PB1_science_protocol':ref(protocol_path),
        'hypothesis_id':'PB1','budget_hypothesis_id':'PB1','engineering_only':False,'maximum_attempts':1,
        'workers':4,'training_wall_seconds':21600,'project_path':str(ROOT),'PB1_evaluation_case':'auxiliary_before',
        'policy_seed':2026110904,'series_count':60,'matchups':cells,'stop_on_internal_fallback':True,
        'TR17_lineage_parent_run_id':'20261109T193641Z_pb1-cpu-original-parent-001_024997',
        'primary_change':'Frozen before-BC auxiliary model on the same three actual policy/deck opponents,10BO3 per physical seat each',
        'success_criteria':'All60 fixed completeBO3 reliable with zeroinvalid/fallback/timeout; descriptive native compatibility and throughput only'}
    register(ROOT/'configs/pb1-auxiliary-before-evaluation-001.json',eval_config)
    state.update(updated_at=utcnow(),current_phase='PB1_AUXILIARY_OPPONENT_STAGE',last_completed_action='Actual joint acceptance admitted fixed auxiliary102 only; main BC/C/D science blocked')
    atomic_json(state_path,state)
    latest_path=ROOT/'research/autonomy/latest-continuation.json'
    latest=read_json(latest_path)
    latest.update(at=utcnow(),PB1=phase,current_phase=state['current_phase'],next_action='Fixed auxiliary-before60CPU BO3, then original OPPONENT_BC102; seal actual opponent before C engineering and freezing main equal PPO volume')
    atomic_json(latest_path,latest)
    print({'staged_protocol':ref(protocol_path),'OPPONENT_BC_train_BO3':102,'before_BO3':60,'main_BC_and_PPO_blocked':True})


if __name__=='__main__':main()
