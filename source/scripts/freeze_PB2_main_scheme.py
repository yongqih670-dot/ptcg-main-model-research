"""Freeze matched inherited-BC/C-D inputs before either new PPO arm runs."""
from pathlib import Path
import argparse,copy,hashlib,json,math,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.pb1_data_contract import deck_digest


def ref(path):
    path=Path(path);return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}


def freeze(spec):
    result=copy.deepcopy(spec);folder=ROOT/result['path']
    result['files']={f.relative_to(folder).as_posix():sha256(f) for f in sorted(folder.rglob('*')) if f.is_file() and f.suffix!='.pyc' and '__pycache__' not in f.parts}
    deck=list(map(int,(folder/'deck.csv').read_text(encoding='utf-8-sig').split()));assert len(deck)==60
    result['exact_deck_sha256']=deck_digest(deck);return result


def main():
    began=time.monotonic();parser=argparse.ArgumentParser();parser.add_argument('--origins-run',required=True);a=parser.parse_args()
    sp=ROOT/'research/autonomy/state.json';s=read_json(sp);ph=s['forward_phases']['PB2'];policy_path=ROOT/'research/autonomy/policy.json';policy=read_json(policy_path)
    assert not s.get('active_job') and not s.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
    assert ph['HDD4_migration']['status']=='complete' and not ph.get('main_science_protocol') and 'C' not in ph['arms']
    base=ROOT/'research/autonomy/activations/PB2-coverage-20261111';native_path=base/'native-development-v1/metrics.json';native=read_json(native_path)
    assert native['complete'] and native['series_returned']==360
    origins=ROOT/'runs'/a.origins_run;transfer=read_json(origins/'metrics.json')
    assert a.origins_run in ph['data_job_ids'] and transfer['complete'] and transfer['new_BC_optimizer_steps']==transfer['new_PPO_effective_unique']==0
    for row in transfer['outputs'].values():assert sha256(ROOT/row['path'])==row['sha256'] and (ROOT/row['path']).stat().st_size==row['bytes']
    bc=ROOT/transfer['BC_bundle'];assert sha256(bc/'model.pt')==transfer['BC_model_sha256']
    parent=ROOT/'agents/learned/pb2-shared-support-v1';own=deck_digest(list(map(int,(parent/'deck.csv').read_text().split())))
    assert own==deck_digest(list(map(int,(bc/'deck.csv').read_text().split())))=='da197928734af4c257ea8526ea7d31267ed8cb5f88cf240dab9835975bb4e685'
    plan=read_json(base/'FROZEN_NATIVE_DEVELOPMENT_PLAN.json');coverage=read_json(ROOT/'research/autonomy/proposals/PB2-coverage-expansion-20261111/COVERAGE_WITH_SUPPLEMENT.json')
    bydeck={r['deck_sha256']:r for r in coverage['decks']};pool=[];excluded=[]
    for item in plan['policies']:
        cell=native['cells'][item['policy_id']]
        if not cell['legal_native_coverage_complete']:excluded.append({'policy':item,'actual_cell':cell});continue
        spec=freeze(read_json(ROOT/'agents/learned/pb2-opponent-pool-v1'/item['policy_id']/'spec.json'));assert spec['exact_deck_sha256']==item['deck_sha256']
        spec['archetype']=item['archetype']
        pool.append(spec)
    rules={r['reference']['id']:r['reference'] for r in read_json(ROOT/'configs/pb1-cpu-native-deck-probe-002.json')['matchups']}
    for name,archetype in [('archaludon','metal_tank'),('alakazam','psychic_counters')]:
        spec=freeze(rules[name]);spec.update(id='PB2-established-'+name,archetype=archetype);pool.append(spec)
    learned=[r for r in pool if r['kind']=='zone_memory_rl'];established=[r for r in pool if r['kind']!='zone_memory_rl']
    assert learned and established and len({r['archetype'] for r in pool})>=4
    old_total=sum(bydeck[r['exact_deck_sha256']]['old_sample_appearances'] for r in learned)
    recent_total=sum(bydeck[r['exact_deck_sha256']]['recent_supplement_appearances'] for r in learned)
    assert old_total>0 and recent_total>0
    for r in learned:
        d=bydeck[r['exact_deck_sha256']];r['weight']=.25*(d['old_sample_appearances']/old_total+d['recent_supplement_appearances']/recent_total)
    for r in established:r['weight']=.5/len(established)
    assert abs(sum(r['weight'] for r in pool)-1)<1e-9
    oldph=s['forward_phases']['PB1'];oldpanel=read_json(ROOT/oldph['main_native_policy_deck_panel']['path'])
    held=[freeze(r['policy']) for r in oldpanel['opponents'] if not r['overlaps_PPO_training_opponents']]
    assert len(held)==3 and not {r['id'] for r in held}.intersection(r['id'] for r in pool)
    folder=base/'main-scheme-inherited-BC960-20261113';folder.mkdir(exist_ok=False)
    (folder/'STATE_BEFORE.bin').write_bytes(sp.read_bytes());(folder/'POLICY_BEFORE.bin').write_bytes(policy_path.read_bytes())
    opponents=folder/'FROZEN_PPO_OPPONENTS.json'
    atomic_json(opponents,{'at':utcnow(),'opponents':pool,'same_C_D_distribution':True,'exact_legal_native_development':ref(native_path),
        'excluded_only_for_actual_native_reliability_not_win_rate':excluded,'weight_basis':'Half established public rules, half shared learned policies. Learned mass is equal mixture of old7998/recent800 exact-list frequency conditional on legally covered learned lists; no fit to candidate wins.',
        'conditional_covered_old_appearances':old_total,'conditional_covered_recent_appearances':recent_total,'no_ladder_representativeness_claim':True,'fixed_before_both_actual_arm_acceptances_and_science':True})
    all_opponents=[{'policy':r,'overlaps_PPO_training_opponents':True} for r in pool]+[{'policy':r,'overlaps_PPO_training_opponents':False} for r in held]
    panel=folder/'FROZEN_FINAL_NATIVE_PANEL.json'
    atomic_json(panel,{'at':utcnow(),'opponents':all_opponents,'heldout_definition':'Exact policy/deck pairs withheld from current PB2 C/D PPO only; archetypes, teacher components and earlier project evaluation may overlap. No unseen-lineage or forward-time generalization claim.',
                      'same_own_exact_deck_for_parent_BC_C_D':own})
    cells=[{'cell_id':candidate+'__'+r['policy']['id'],'candidate_id':candidate,'opponent_id':r['policy']['id'],
            'series_count':40 if r['overlaps_PPO_training_opponents'] else 60} for candidate in ['parent','BC','C','D'] for r in all_opponents]
    def comparison(left,right,seed,weights):return {'left_policy':left,'right_policy':right,'bootstrap_seed':seed,'opponent_weights':weights,'bootstrap_complete_BO3_replicates':20000,'minimum_score_gain':.05,'confidence_level':.95,'paired_environment_claim':False}
    analysis=folder/'FROZEN_FINAL_ANALYSIS.json';held_weights={r['id']:1/len(held) for r in held}
    atomic_json(analysis,{'at':utcnow(),'evaluation_case':'final_independent','frozen_cell_definitions':cells,'primary_comparison':'D_minus_C_current_PPO_heldout',
        'comparisons':{'D_minus_C_current_PPO_heldout':comparison('D','C',2026111301,held_weights),
                       'C_minus_parent_current_PPO_heldout':comparison('C','parent',2026111302,held_weights),
                       'D_minus_BC_current_PPO_heldout':comparison('D','BC',2026111303,held_weights),
                       'D_minus_C_training_distribution':comparison('D','C',2026111304,{r['id']:r['weight'] for r in pool})},
        'secondary_comparisons_descriptive_only':True,'no_sample_extension_checkpoint_selection_or_environment_pairing':True,
        'all_failures_draws_seats_and_complete_BO3_retained':True,'primary_gain_at_least_0_05_and_95pct_lower_above_zero':True})
    inherited=oldph['arms']['BC'];old_proto=read_json(ROOT/ph['frozen_science_protocol']['path']);oldmain=read_json(ROOT/oldph['main_science_protocol']['path'])
    prior_common=[{'run_id':rid,'metrics':ref(ROOT/'runs'/rid/'metrics.json')} for rid in oldph['evaluation_run_ids'] if read_json(ROOT/'runs'/rid/'config.json').get('PB1_evaluation_case') in ('main_BC_before','main_BC_final')]
    assert len(prior_common)==2 and all(read_json(ROOT/v['metrics']['path'])['complete'] for v in prior_common)
    inputs=folder/'FROZEN_MAIN_INPUTS.json'
    atomic_json(inputs,{'at':utcnow(),'own_deck_bindings':{'C':own,'D':own,'BC':own},'original_C_D_zero_origins':transfer['outputs'],
        'inherited_completed_BC_source':inherited['latest_state_seal'],'actual_public_support_transfer':ref(origins/'metrics.json'),'original_shared_opponent_complete':ph['arms']['OPPONENT_BC']['latest_state_seal'],
        'own_candidate_count':1,'own_choice_basis':'Retain the existing exact Dragapult deck and the only completed matched full-BC lineage; no unadapted alternate deck is selected.',
        'prior_actual_matched_parent_BC_common_panel':prior_common,'prior_panel_limit':'Those completed parent/BC outcomes used legacy support. Their results are reused without claiming a fresh expanded-schema comparison; final new native panel evaluates both expanded forms.',
        'current_expanded_parent_development':ref(native_path),'original500_test_unopened':True})
    protocol=copy.deepcopy(old_proto);protocol.update(at=utcnow(),schema='PB2_fixed_inherited_BC960_equal_PPO_public_support_v1',
        scope='Completed original BC960 transferred through the same fixed public expansion; new C/D equal fresh-Adam PPO and new frozen final native BO3. No repeat BC and no engineering weights adopted.',
        closed_shared_opponent_protocol=ph['frozen_science_protocol'],matched_main_BC_original_seal=inherited['latest_state_seal'],
        matched_main_BC_transfer=ref(origins/'metrics.json'),main_BC_new_updates=0,inherited_main_BC_BO3=960,inherited_main_BC_optimizer_steps=830,
        BC_settings={**old_proto['BC_settings'],'BC':oldmain['BC_settings']['BC']},BC_seeds={**old_proto['BC_seeds'],'BC':oldmain['BC_seeds']['BC']},
        BC_stop_points={**old_proto['BC_stop_points'],'BC':[960]},PPO_effective_unique_decisions_per_arm=32768,PPO_seed=2026111102,
        frozen_PPO_opponents=ref(opponents),native_panel=ref(panel),final_analysis_protocol=ref(analysis),frozen_main_inputs=ref(inputs),
        optimizer_rule='Original complete BC Adam/RNG preserved; C/D start independent fresh equal PPO Adam and the same frozen seed.',
        actual_complete_BO3_and_minibatch_overrun_reported=True,full_game_GRU_BPTT_no_truncation=True,FP32_and_original_PPO_settings_unchanged=True,
        C_and_D_science_requires_both_actual_GPU_PPO_acceptance=True,engineering_positive_states_not_adopted=True,
        evaluation_cases={'final_independent':{'BO3':sum(r['series_count'] for r in cells),'fixed_cells':cells},
                          'offline_test_acquire_audit':oldmain['evaluation_cases']['offline_test_acquire_audit'],
                          'offline_test_teacher':oldmain['evaluation_cases']['offline_test_teacher']},
        evaluation_policy_seeds={'final_independent':2026111305},offline500_unopened=True,final_pool_champion_or_submission_authorized=False)
    protocol_path=folder/'MAIN_SCIENCE_PROTOCOL.json';atomic_json(protocol_path,protocol)
    execution=folder/'MAIN_EXECUTION_PROTOCOL.md'
    execution.write_text('PB2 main continuation: retain the exact existing own deck; reuse completed original BC960/830 under the explicit same public-support transfer. No new BC training. Freeze C/D+32768 each, identical original PPO settings/fresh Adam/seed and fixed opponents, both actual independent native/GPU/cold cases before science, then the fixed four-model final panel and unopened500 teacher test. All failures and fees retained; same sole controller, one shared GPU4-7, HDD4 ownership/free20GiB, two recovery points/800s, final8GPU/12CPU/6raw; no Goal/chat/agent/heartbeat/finalpool/champion/submission.\n',encoding='utf-8')
    # Budget changes use measured remaining work plus30%; old counters never reset.
    native_run=ph['last_evaluation_run_id'];nm=read_json(ROOT/'runs'/native_run/'metrics.json');assert nm['complete'] and nm['series_returned']==360
    actual_seconds=sum(r.get('counted_execution_seconds',r['seconds']) for r in read_json(ROOT/'runs'/native_run/'attempts.json'))
    if nm.get('return_support_run_id'):
        actual_seconds+=sum(r.get('counted_execution_seconds',r['seconds']) for r in read_json(ROOT/'runs'/nm['return_support_run_id']/'attempts.json'))
    original_count=len(read_json(ROOT/'runs'/native_run/'SOURCE_INPUTS.json')['parameters']['prior_local_result_ids'])
    native_rate=actual_seconds/(360-original_count)
    training_need=math.ceil(1.3*2);evaluation_need=math.ceil(1.3*5)
    before_caps={'phase_raw_limits':copy.deepcopy(ph['raw_limits']),'project_research_raw_max':policy['budget']['executed_research_experiments_max']}
    ph['raw_limits']['training']=max(ph['raw_limits']['training'],len(ph['training_run_ids'])+training_need)
    ph['raw_limits']['evaluation']=max(ph['raw_limits']['evaluation'],len(ph['evaluation_run_ids'])+evaluation_need)
    policy['budget']['executed_research_experiments_max']=max(policy['budget']['executed_research_experiments_max'],s['budget_used']['executed_research_experiments']+training_need+evaluation_need+6)
    planned_gpu=1.3*(2*32768*(23070.837048942/41019)+2*1800)
    planned_cpu=1.3*(sum(v['series_count'] for v in cells)*native_rate+1800+1000+800+3600+1000)
    gpu_used=s['budget_used']['gpu_job_wall_hours']-ph['baseline_budget_used']['gpu_job_wall_hours'];cpu_used=s['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours']
    ph['GPU_hours_max']=max(ph['GPU_hours_max'],math.ceil(gpu_used+planned_gpu/3600));ph['CPU_hours_max']=max(ph['CPU_hours_max'],math.ceil(cpu_used+planned_cpu/3600))
    ph['combined_hours_max']=max(ph['combined_hours_max'],math.ceil(gpu_used+cpu_used+(planned_gpu+planned_cpu)/3600))
    for kind,reserve in [('gpu',8),('cpu',12)]:
        need=s['budget_used'][kind+'_job_wall_hours']+(planned_gpu if kind=='gpu' else planned_cpu)/3600+reserve
        policy['budget'][kind+'_job_wall_hours_max']=max(policy['budget'][kind+'_job_wall_hours_max'],math.ceil(need))
    forecast=folder/'PROSPECTIVE_MEASURED_BUDGET.json'
    atomic_json(forecast,{'at':utcnow(),'authority':ph['authority'],'cost_margin_factor':1.3,'before_caps':before_caps,'after_phase_raw_limits':ph['raw_limits'],
        'after_project_research_raw_max':policy['budget']['executed_research_experiments_max'],'original_counts':{'training':len(ph['training_run_ids']),'evaluation':len(ph['evaluation_run_ids']),'project_research':s['budget_used']['executed_research_experiments']},
        'measured_native_seconds_per_returned_new_BO3':native_rate,'native_measurement_run':native_run,'planned_GPU_seconds_with_margin':planned_gpu,'planned_CPU_seconds_with_margin':planned_cpu,
        'GPU_rate_source':'TR17B003 actual23070.837048942GPU seconds/41019effective unique; transferred as a forecast, not a guaranteed PB2 runtime.',
        'offline_analysis_and_support_seconds_are_inherited_planning_allowances_not_new_measurements':8200,'final_GPU8_CPU12_raw6_protected':True,'no_science_sample_or_original_ticket_extended':True})
    ph.setdefault('budget_amendments',[]).append(ref(forecast));policy['updated_at']=utcnow();atomic_json(policy_path,policy)
    ph['arms']['BC']={'training_finished':True,'inherited_completed_scientific_stage':'PB1','latest_scientific_source':inherited['latest_scientific_source'],
        'latest_state_seal':inherited['latest_state_seal'],'actual_BC_complete_BO3':960,'actual_BC_nonforced_exposures':257417,'actual_positive_optimizer_steps':830,
        'new_PB2_BC_optimizer_steps':0,'expanded_support_transfer':ref(origins/'metrics.json'),
        'exported_endpoint':{'bundle_path':transfer['BC_bundle'],'spec':ref(bc/'spec.json'),'model':ref(bc/'model.pt')}}
    for role in ['C','D']:ph['arms'][role]={'initial_CPU_origin':transfer['outputs'][role],'positive_optimizer_state_exists':False,'latest_scientific_source':None,'training_finished':False}
    ph.update(protocol=ref(execution),main_science_protocol=ref(protocol_path),frozen_science_protocol=ref(protocol_path),frozen_PPO_opponents=ref(opponents),
              main_native_policy_deck_panel=ref(panel),final_analysis_protocol=ref(analysis),scientific_training_admitted=False,PPO_acceptance_complete=False,PPO_arm_difference_acceptance={})
    template=read_json(base/'OPPONENT_TRAINING_TEMPLATE.json');original_config=read_json(ROOT/'configs/pb2-opponent-bc-science-012.json')
    registry_path=ROOT/'research/autonomy/PB2-approved-configurations.json';registry=read_json(registry_path);configs={}
    for role,bundle in [('C',parent),('D',bc)]:
        training=copy.deepcopy(template)
        for key in list(training):
            if key=='bc' or key.startswith('BC_') or key=='supervised_dataset_manifest':training.pop(key)
        training.update(PB2_arm=role,seed=2026111102,target_decisions=1024,PB2_native_acceptance=True,PB2_engineering_case='cut',bundle_path=bundle.relative_to(ROOT).as_posix(),parent_model_sha256=sha256(bundle/'model.pt'))
        training['ppo']=copy.deepcopy(protocol['ppo']);training['ppo']['rollout_complete_learner_decisions']=128
        training['league']['fixed_opponents']=pool
        training['league'].update(engineering_probe_opponent_id='PB2-established-'+('archaludon' if role=='C' else 'alakazam'),disposable_engineering_probe=True)
        tp=folder/('training-'+role+'-native-cut.json');atomic_json(tp,training)
        c=copy.deepcopy(original_config)
        for key in ['source_run_id','source_v2','existing_restore_source','PB2_latest_scientific_state_seal','PB2_failed_source_interruption','PB2_frozen_start','PB2_finish_current_BC_on_disconnect','PB2_inline_GPU_restore_obligation','PB2_acceptance_bundle','PB2_supervised_dataset_local','PB2_supervised_source_map']:c.pop(key,None)
        c.update(ph['server_configuration_overrides']);c.update(PB2_role='engineering',PB2_arm=role,PB2_learning_role=role,engineering_only=True,
            target_decisions=1024,training_wall_seconds=1800,framework_v3_manifest=ph['current_runtime_candidate'],PB2_protocol=ph['protocol'],PB2_science_protocol=ref(protocol_path),
            PB2_fork_input=transfer['outputs'][role],PB2_frozen_input_manifest=ref(inputs),PB2_opponent_panel=ref(opponents),PB2_engineering_case='cut',PB2_native_adapter_comparison=False,
            training_config_template=tp.relative_to(ROOT).as_posix(),training_config_template_sha256=sha256(tp),reserved_future_bytes=2*2**30,
            local_archive_sources=[],inline_archive_postflight=True,PB2_input_capsule={'run_id':'20261111T120021Z_pb2-opponent-bc-science-003_54168f','manifest_sha256':sha256(ROOT/'runs/20261111T120021Z_pb2-opponent-bc-science-003_54168f/remote-training-manifest.json')},
            primary_change='Disposable real '+role+' native full-actor PPO/cold difference cut from original zero origin; no scientific credit or engineering checkpoint adoption',
            success_criteria='Genuine inherited qkv/FFN/GRU/zone positive Adam, full-game BPTT, frozen1e-4 input parity, two real exact cold points and next-step5e-6, all original ACKs, same frozen multi-deck opponents; no relaxed gates')
        path=ROOT/('configs/pb2-'+role+'-native-PPO-acceptance-001.json');assert not path.exists();atomic_json(path,c)
        digest=hashlib.sha256(json.dumps(c,sort_keys=True,separators=(',',':')).encode()).hexdigest();registry['configs'][digest]={**ref(path),'role':'engineering','actual_CPU_origin':transfer['outputs'][role]};configs[role]=ref(path)
    atomic_json(registry_path,registry)
    from ptcg_lab.pb2_scope import validate_stage
    from ptcg_lab.shared_server_safety import validate_shared_server_job
    for row in configs.values():
        c=read_json(ROOT/row['path']);validate_stage(ROOT,c,policy,s,False,False);validate_shared_server_job(ROOT,c,s)
    ph['prepared_PPO_engineering']=configs;ph['last_prepared_config']=configs['C'];ph['next_action']='Real same-input C and D disposable native PPO/cold cuts, then original zero scientific C/D+32768 each and frozen final panel; no repeat BC.'
    fee=folder/'PREPARATION_CPU.json';cost=time.monotonic()-began+2;atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'new_raw':0,'new_optimizer_steps':0});s['budget_used']['cpu_job_wall_hours']+=cost/3600;ph['support_CPU_receipts'].append(ref(fee));ph['CPU_seconds_charged']=(s['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
    s.update(updated_at=utcnow(),current_phase='PB2_MAIN_FROZEN_BOTH_ARM_ACCEPTANCE_PENDING',last_completed_action='Inherited BC960 reused under exact common public expansion; matched C/D original zero origins and fixed native protocol frozen; science still held',next_action=ph['next_action']);atomic_json(sp,s)
    lp=ROOT/'research/autonomy/latest-continuation.json';l=read_json(lp);l.update(at=utcnow(),PB2=ph,current_phase=s['current_phase'],next_action=ph['next_action'],budget_snapshot=s['budget_used']);atomic_json(lp,l)
    print({'complete':True,'configs':configs,'PPO_target_each':32768,'training_opponents':len(pool),'heldout_policy_decks':len(held),'final_native_BO3':sum(r['series_count'] for r in cells),'new_BC_steps':0,'science_admitted':False},flush=True)


if __name__=='__main__':main()
