"""Freeze measured main BC/C-D endpoints and inference before main-model outcomes."""
from pathlib import Path
import argparse
import copy
import math
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from scripts.prepare_PB1_auxiliary_stage import freeze_spec,ref


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--ppo-target',type=int,required=True,choices=[8192,16384,24576,32768])
    p.add_argument('--forecast',required=True,type=Path)
    p.add_argument('--pilot',type=int,default=500,choices=[400,480,500])
    a=p.parse_args()
    state_path=ROOT/'research/autonomy/state.json';s=read_json(state_path);phase=s['forward_phases']['PB1']
    if s.get('active_run_id') or s.get('active_job'):raise ValueError('Only the idle sole controller may freeze main science')
    if (phase['arms']['BC'].get('positive_optimizer_state_exists') or phase.get('main_science_protocol')
            or 'C' not in phase.get('PPO_arm_difference_acceptance',{})
            or not phase['arms']['OPPONENT_BC'].get('training_finished')):
        raise ValueError('Actual C engineering and auxiliary endpoint required before untouched main BC')
    forecast_path=a.forecast.resolve();forecast=read_json(forecast_path)
    if not forecast_path.is_relative_to(ROOT) or not forecast.get('complete'):
        raise ValueError('A concrete measured whole-route cost forecast is required')
    if (forecast.get('PPO_target_per_arm')!=a.ppo_target or forecast.get('BC_pilot_BO3')!=a.pilot
            or forecast.get('BC_final_BO3')!=960 or forecast.get('all_final_reserves_protected') is not True
            or forecast.get('phase_compute_storage_and_research_raw_caps_fit') is not True):
        raise ValueError('The actual measured forecast must cover these exact frozen endpoints within effective caps')
    used= s['budget_used'];baseline=phase['baseline_budget_used']
    gpu_left=(phase['GPU_hours_max']-(used['gpu_job_wall_hours']-baseline['gpu_job_wall_hours']))*3600
    cpu_left=(phase['CPU_hours_max']-(used['cpu_job_wall_hours']-baseline['cpu_job_wall_hours']))*3600
    for name,remaining in [('planned_GPU_seconds_with_margin',gpu_left),('planned_CPU_seconds_with_margin',cpu_left)]:
        value=forecast.get(name)
        if type(value) not in (float,int) or not math.isfinite(value) or not 0<value<=remaining:
            raise ValueError('Measured complete-route compute forecast exceeds the effective remainder: '+name)
    for name,remaining in [('planned_training_raws',phase['raw_limits']['training']-len(phase['training_run_ids'])),
                           ('planned_evaluation_raws',phase['raw_limits']['evaluation']-len(phase['evaluation_run_ids']))]:
        if type(forecast.get(name)) is not int or not 0<forecast[name]<=remaining:
            raise ValueError('Measured complete-route raw forecast exceeds the confirmed cap: '+name)
    if forecast.get('cost_margin_factor',0)<1.3:
        raise ValueError('Keep a measured thirty-percent planning margin within existing caps')
    base=ROOT/'research/autonomy/activations/PB1-public-replay-20261109'
    folder=base/'main-science-frozen-20261110';folder.mkdir(exist_ok=False)
    (folder/'state.before.bin').write_bytes(state_path.read_bytes())
    old_protocol_ref=phase['frozen_science_protocol'];old_protocol=read_json(ROOT/old_protocol_ref['path'])
    panel_ref=phase['frozen_PPO_opponents'];panel=read_json(ROOT/panel_ref['path'])
    if sha256(ROOT/panel_ref['path'])!=panel_ref['sha256']:raise ValueError('Actual fixed PPO panel changed')
    training_opponents=panel['opponents']
    public=read_json(ROOT/'configs/evaluation/tr12_development_template.json')['matchups']
    lucario=freeze_spec(next(c['reference'] for c in public if c['reference']['id']=='lucario'))
    lucario.update(id='PB1-heldout-lucario',archetype='fighting_mega')
    grass=freeze_spec({'id':'PB1-heldout-stock-grass','kind':'public_rule',
        'path':'agents/frozen/ppo-zero-anchor','lineage':'dipam_unown_gradiant_ppo',
        'parameters':{'_actor_seat_mode':'zero'},'archetype':'grass_pretrained'})
    kangaskhan=freeze_spec(read_json(ROOT/'agents/learned/pb1-native-candidate-27d93fec-v2/spec.json'))
    kangaskhan.update(id='PB1-heldout-parent-kangaskhan',archetype='kangaskhan')
    heldout=[lucario,grass,kangaskhan]
    if {r['id'] for r in heldout}.intersection(r['id'] for r in training_opponents):
        raise ValueError('Held-out means a different frozen policy/deck pair from PB1 C/D sampling')
    all_opponents=[{'policy':r,'overlaps_PPO_training_opponents':True} for r in training_opponents]
    all_opponents += [{'policy':r,'overlaps_PPO_training_opponents':False} for r in heldout]
    native_path=folder/'FROZEN_NATIVE_POLICY_DECK_PANEL.json'
    atomic_json(native_path,{'at':utcnow(),'opponents':all_opponents,
        'heldout_definition':'Held out only from PB1 C/D PPO sampling, not certified unseen across all prior project work or upstream pretraining',
        'kangaskhan_same_deck_different_policy_from_auxiliary_training_opponent':True,
        'all_learner_variants_same_selected_concrete_dragapult_deck':True})
    def cells(ids,final=False):
        result=[]
        for candidate in ids:
            for row in all_opponents if final else all_opponents[:len(training_opponents)]:
                opponent=row['policy']
                n=(100 if row['overlaps_PPO_training_opponents'] else 200) if final else 40
                result.append({'cell_id':candidate+'__'+opponent['id'],'candidate_id':candidate,
                               'opponent_id':opponent['id'],'series_count':n})
        return result
    definitions={'main_BC_before':cells(['parent']),'main_BC_pilot':cells(['BC_pilot']),
                 'main_BC_final':cells(['BC']),'final_independent':cells(['parent','BC','C','D'],True)}
    weights={r['id']:1/len(heldout) for r in heldout}
    def comparison(left,right,seed,distribution):
        return {'left_policy':left,'right_policy':right,'bootstrap_seed':seed,
                'opponent_weights':distribution,'bootstrap_complete_BO3_replicates':20000,
                'minimum_score_gain':.05,'confidence_level':.95,'paired_environment_claim':False}
    analysis_path=folder/'FROZEN_FINAL_ANALYSIS.json'
    atomic_json(analysis_path,{'at':utcnow(),'evaluation_case':'final_independent',
        'frozen_cell_definitions':definitions['final_independent'],'primary_comparison':'D_minus_C_PB1_PPO_heldout',
        'comparisons':{'D_minus_C_PB1_PPO_heldout':comparison('D','C',2026111011,weights),
                       'C_minus_parent_PB1_PPO_heldout':comparison('C','parent',2026111012,weights),
                       'D_minus_BC_PB1_PPO_heldout':comparison('D','BC',2026111013,weights),
                       'D_minus_C_frozen_training_distribution':comparison('D','C',2026111014,{r['id']:r['weight'] for r in training_opponents})},
        'secondary_comparisons_descriptive_only':True,'no_sample_extension_or_checkpoint_selection':True,
        'no_environment_pairing_claim':True,'primary_requires_gain_at_least_0_05_and_95pct_lower_above_zero':True})
    dataset_ref=phase['compiled_supervised_datasets']['BC'];dataset=read_json(ROOT/dataset_ref['path'])
    if dataset['train_complete_BO3']!=960 or dataset['validation_complete_BO3']!=141 or dataset['test_rows_included']:
        raise ValueError('The frozen actual main qualified cohort changed')
    template=read_json(ROOT/'research/autonomy/activations/PB1-public-replay-20261109/training-joint-supervised-engineering-002.json')
    training=copy.deepcopy(template)
    training.update(PB1_arm='BC',seed=2026110902,
        supervised_dataset_manifest={'path':'inputs/PB1-BC-full-dataset.json','sha256':dataset_ref['sha256']},
        BC_stop_after_training_BO3=a.pilot,BC_validation_episode_ids=[g['episode_id'] for g in dataset['validation_groups']])
    training_path=folder/f'training-main-BC-pilot{a.pilot}.json';atomic_json(training_path,training)
    protocol=copy.deepcopy(old_protocol)
    protocol.update(at=utcnow(),schema='PB1_frozen_main_full_BC_equal_PPO_native_evaluation_v1',
        scope='Fixed one-pass main qualified BC then same-input C/D PPO, independent frozen native panel and untouched offline test after all models sealed',
        auxiliary_own_deck=old_protocol['own_deck'],own_deck=training['bundle_path'],
        actual_qualified_training_BO3=960,actual_qualified_validation_BO3=141,
        previous_closed_auxiliary_protocol=old_protocol_ref,actual_auxiliary_stage_result=phase['auxiliary_stage_complete'],
        measured_whole_route_forecast=ref(forecast_path),frozen_PPO_opponents=panel_ref,
        future_D_engineering_admission=forecast['future_D_engineering_admission'],
        future_C_D_per_job_reserved_growth_bytes=forecast['future_C_D_per_job_reserved_growth_bytes'],
        native_panel=ref(native_path),final_analysis_protocol=ref(analysis_path),
        PPO_effective_unique_decisions_per_arm=a.ppo_target,
        BC_stop_points={'OPPONENT_BC':[102],'BC':[a.pilot,960]},
        BC_validation_episode_ids={'OPPONENT_BC':old_protocol['BC_validation_episode_ids']['OPPONENT_BC'],
                                   'BC':training['BC_validation_episode_ids']},
        evaluation_cases={**old_protocol['evaluation_cases'],**{name:{'BO3':sum(c['series_count'] for c in rows),'fixed_cells':rows} for name,rows in definitions.items()}},
        evaluation_policy_seeds={'main_BC_before':2026111005,'main_BC_pilot':2026111006,
                                 'main_BC_final':2026111007,'final_independent':2026111010},
        actual_main_family_train_BO3=960,actual_main_family_validation_BO3=141,
        actual_selected_exact_own_deck_train_BO3=95,actual_selected_exact_own_deck_validation_BO3=105,
        full_main_nonforced_supervised_exposures=257417,BC_one_pass_no_extension_or_best_checkpoint=True,
        optimizer_rule='Fresh Adam for BC, fresh equal PPO Adam at each C/D start; original prior states retained',
        D_origin_only_real_finished_main_BC960=True,BC_credit_is_not_PPO_effective_unique=True,
        C_and_D_science_requires_both_actual_GPU_PPO_acceptance=True,
        final_pool_champion_or_submission_authorized=False)
    protocol['evaluation_cases'].update(
        offline_test_acquire_audit={'reserved_complete_BO3_IDs':500,'download_and_open_only_after_all_four_models_sealed':True,
            'no_replacement_of_errors_incompatibilities_or_overlap':True,'CPU_only':True},
        offline_test_teacher={'reserved_source_IDs':500,'policies':['parent','BC','C','D'],'CPU_only':True,
            'eligible_decks_same_frozen_eight_main_BC_lists':True,'whole_BO3_and_both_seats_stay_together':True,
            'teacher_forcing_not_strength':True,'report_all_eligible_and_teacher_component_overlap_separately':True,
            'report_nonforced_joint_NLL_class_accuracy_and_conditional_accuracy':True,
            'whole_BO3_bootstrap_replicates':20000,'bootstrap_seed':2026111015,
            'no_selection_or_further_training_after_opening':True,'no_pure_forward_time_generalization_claim':True})
    protocol['BC_settings']['BC']=training['bc']
    protocol.pop('one_pass_all102_frozen_groups_no_selection',None)
    protocol['scope_main_own_deck']=training['bundle_path']
    protocol_path=folder/'MAIN_SCIENCE_PROTOCOL.json';atomic_json(protocol_path,protocol)
    phase['auxiliary_frozen_science_protocol']=old_protocol_ref
    phase['main_science_protocol']=ref(protocol_path);phase['frozen_science_protocol']=ref(protocol_path)
    phase['main_native_policy_deck_panel']=ref(native_path);phase['final_analysis_protocol']=ref(analysis_path)
    phase['main_BC_initial_training_template']=ref(training_path)
    phase['main_fixed_PPO_target']=a.ppo_target
    state_note='Measured main protocol frozen before any main BC/PPO model outcome; both C/D science still held'
    s.update(updated_at=utcnow(),last_completed_action=state_note,current_phase='PB1_MAIN_BC_FROZEN_PREPARATION')
    atomic_json(state_path,s)
    lp=ROOT/'research/autonomy/latest-continuation.json';latest=read_json(lp)
    latest.update(at=utcnow(),PB1=phase,current_phase=s['current_phase'],budget_snapshot=s['budget_used'],
                  next_action='Run frozen main before panel then original BC pilot; no C/D science before both real arm cases')
    atomic_json(lp,latest)
    print({'protocol':ref(protocol_path),'BC_fixed_stops':[a.pilot,960],
           'PPO_nominal_effective_unique_per_arm':a.ppo_target,'final_native_BO3':4400,'no_main_update_started':True})


if __name__=='__main__':main()
