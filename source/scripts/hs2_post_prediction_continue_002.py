"""Finite blind predictor test then conditional original fixed search panel."""
from pathlib import Path
import os,json,psutil
import copy,math,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.hs1_prediction import frozen_diagnostics
from scripts.hs2_prediction_sequence import state,save,ref,amend,run_script
from scripts.ptcg_ssh_transfer import return_reserve_seconds
BASE=ROOT/'research/autonomy/activations/HS2-scale-prediction-20261116';FOLDER=BASE/'post-prediction-return-002'


def freeze_test():
    s,h=state();selection=read_json(ROOT/h['prediction_selection']['path']);assert set(selection['models'])=={'large','small'}
    for kind in ('large','small'):
        m=read_json(ROOT/h['models'][kind]['metrics']['path']);assert m['complete'] and m['epochs_completed']==5
        assert min(m['distinct_hand_gradient_training_BO3'],m['distinct_value_gradient_training_BO3'])>=10000
    decks=[v['cards'] for v in read_json(ROOT/h['training_deck_prior']['path'])['decks']]
    protocol={'at':utcnow(),'authority':h['authority'],'selection':h['prediction_selection'],'data_index':h['complete_data_index'],
        'reserved_test_BO3':800,'minimum_eligible_BO3':720,'candidate_seed':2026111703,'diagnostics':frozen_diagnostics(decks),
        'rules_frozen_before_first_test_private_label':True,'whole_BO3_bootstrap_replicates':20000,
        'gates':{'hand_NLL_minus_log16_mean_max':-.01,'hand_CI95_upper_below':0,'value_NLL_minus_train_prior_CI95_upper_below':0,
            'unknown_card_Brier_minus_rule_mean_max':0,'proposal_compatible_and_actual_hand_support_min':.8},
        'no_test_model_selection_epoch_extension_or_replacement_rejected_sources':True,
        'historical_reference_remeasured_on_same800_sources_public_prior_and_candidates':True,
        'architecture_difference_includes_representation_and_sequence_not_only_parameters':True}
    path=BASE/'BLIND_TEST_PROTOCOL_FROZEN.json';assert not path.exists();atomic_json(path,protocol);h['test_protocol']=ref(path)
    h['evaluation_job_configurations']={'test':{'ticket_seconds':21600,'return_reserve_seconds':900,
        'output_folder':BASE.relative_to(ROOT).as_posix()+'/blind-test-800','expected_growth_bytes':2*2**30}}
    h.update(status='prediction_blind_test',active_stage='reserved800_test',next_action='Evaluate both fixed variants and historical model on the original sealed800; selected variant fixed by validation; no new training on these targets')
    s['current_phase']='HS2_BLIND_TEST_800';save(s)


def freeze_search():
    s,h=state();old=s['forward_phases']['HS1'];chosen=read_json(ROOT/h['prediction_selection']['path'])['selected_variant'];model=h['models'][chosen]['model']
    # Count/weights/gates were frozen before any new search data or model choice.
    plan=read_json(FOLDER/'SEARCH_FORWARD_DESIGN.json');assert plan['BO3_per_arm']==410
    template=copy.deepcopy(read_json(ROOT/old['search_template']['path']));prior=read_json(ROOT/h['training_deck_prior']['path'])
    template.update(at=utcnow(),authority=h['authority'],predictor=model,prediction_admission=h['prediction_test_result'])
    spec=template['search_spec'];spec.update(kind='hs2_hand_search',hand_model=model['path'],hand_model_sha256=model['sha256'],
        hand_model_format='HS2_ordered_hand_outcome_v1' if chosen=='large' else 'hashed_hand_outcome_v1',
        opponent_deck_priors=[v['cards'] for v in prior['decks']])
    folder=BASE/'search';folder.mkdir(exist_ok=True);path=folder/'SEARCH_TEMPLATE_FROZEN.json';assert not path.exists();atomic_json(path,template);h['search_template']=ref(path)
    h['evaluation_job_configurations']['search_profile']={'ticket_seconds':1800,'return_reserve_seconds':300,
        'output_folder':(folder/'profile-001').relative_to(ROOT).as_posix(),'expected_growth_bytes':512*2**20}
    h.update(status='search_difference_profile',active_stage='expanded_predictor_native_timing',next_action='Reuse accepted D/native/root/masking evidence; measure only new common predictor/prior timing and exact real D memory; then freeze common S1/S2 budget')
    s['current_phase']='HS2_SEARCH_NEW_MODEL_DIFFERENCE';save(s)


def budget_cpu(seconds,raws,ticket,evidence):
    s,h=state();assert not s['active_run_id'];h['raw_limits']['evaluation']=max(h['raw_limits']['evaluation'],len(h['evaluation_run_ids'])+raws)
    h['raw_limits']['engineering']=max(h['raw_limits']['engineering'],len(h['engineering_run_ids'])+1);save(s)
    amend(FOLDER,'cpu',seconds,raws,ticket,evidence)


def continue_route():
    ready=read_json(BASE/'POST_PREDICTION_PROGRAM_READY.json')
    accepted=read_json(FOLDER/'FROZEN_PROGRAM.json')
    for binding in ready['sources']:
        expected=accepted['fixed_test_worker']['sha256'] if binding['path']=='scripts/hs2_prediction_test_worker.py' else binding['sha256']
        assert sha256(ROOT/binding['path'])==expected
    s,h=state();end=h['finite_prediction_sequence']['deadline_unix'];index=0
    assert h['test_protocol'] and sha256(ROOT/h['test_protocol']['path'])==h['test_protocol']['sha256']
    assert read_json(ROOT/h['test_protocol']['path'])['selection']==h['prediction_selection']
    assert h.get('prediction_test_result')
    if h.get('search_template'):assert sha256(ROOT/h['search_template']['path'])==h['search_template']['sha256']
    assert sha256(ROOT/h['prediction_test_result']['path'])==h['prediction_test_result']['sha256']
    journal=BASE/'blind-test-800/test-results.jsonl'
    assert sha256(journal)==accepted['original_complete_test_journal']['sha256']
    assert len(journal.read_bytes().splitlines())==800
    try:
        metrics=read_json(ROOT/h['prediction_test_result']['path'])
        assert metrics['complete'] and metrics['processed_BO3']==800 and metrics['report_only_finalization_no_repeated_inference']
        if not metrics['prediction_admission_passed']:
            s,h=state();h.update(status='prediction_gate_not_supported',active_stage='prediction_stage_complete',next_action='Selected predictor failed original heldout quality gates; report all variants, retain every outcome and stop conditional search/PPO')
            s['current_phase']='HS2_PREDICTION_GATE_NOT_SUPPORTED';save(s);atomic_json(FOLDER/'COMPLETE.json',{'at':utcnow(),'prediction_result':h['prediction_test_result'],'search_started':False,'PPO_credit':0});return
        if not h.get('search_template'):freeze_search()
        s,h=state();assert read_json(ROOT/h['search_template']['path'])['predictor']==model_ref(h)
        budget_cpu(1800,0,1800,h['prediction_test_result']);index+=1
        run_script(FOLDER,index,'scripts/hs2_evaluation_job.py',['search_profile'],1800,end)
        s,h=state();rid=h['last_engineering_run_id'];m=read_json(ROOT/'runs'/rid/'metrics.json');assert m['complete'] and m['accepted']
        h['search_actual_acceptance']=ref(ROOT/'runs'/rid/'metrics.json');folder=BASE/'search';old=s['forward_phases']['HS1'];old_schedule=read_json(ROOT/old['search_schedule']['path'])
        schedule=copy.deepcopy(old_schedule);template=read_json(ROOT/h['search_template']['path']);budget=m['budget']
        for arm,mode in (('S1','uniform'),('S2','learned')):
            schedule['policies'][arm]={**template['search_spec'],'id':arm,'posterior_mode':mode,
                'samples':budget['worlds'],'candidates':budget['candidates'],'rollout_steps':budget['rollout_steps'],'wall_seconds':budget['wall_seconds']}
        schedule.update(at=utcnow(),actual_acceptance=h['search_actual_acceptance'],budget=budget,HS2_new_common_predictor=model_ref(h))
        # S0 has neither predictor nor deck prior. All real D/opponent/seat/seed
        # tasks are byte-equivalent to the sealed historical complete410.
        assert schedule['policies']['S0']==old_schedule['policies']['S0'] and schedule['tasks']==old_schedule['tasks'] and schedule['opponents']==old_schedule['opponents'] and schedule['policy_seed']==old_schedule['policy_seed']
        old_source=old['search_completed']['S0'];old_m=read_json(ROOT/old_source['metrics']['path'])
        for key in ('metrics','series'):assert sha256(ROOT/old_source[key]['path'])==old_source[key]['sha256']
        assert old_m['complete'] and old_m['series_returned']==410 and all(old_m['summary'][k]==0 for k in ('errors','invalid_actions','internal_random_fallbacks','timeouts'))
        protocol=read_json(ROOT/old_schedule['search_protocol']['path']);protocol.update(at=utcnow(),authority=h['authority'],
            HS2_forward_design=ref(FOLDER/'SEARCH_FORWARD_DESIGN.json'),S0_exact_input_reuse=old_source,selected_predictor=model_ref(h))
        path=folder/'SEARCH_PROTOCOL_FROZEN.json';atomic_json(path,protocol);schedule['search_protocol']=ref(path);path=folder/'SCHEDULE_FROZEN.json';atomic_json(path,schedule);h['search_schedule']=ref(path)
        h['search_completed']={'S0':old_source};save(s)
        forecast=max(5.,max(x['seconds'] for x in m['native_mode_benchmarks'])) if all('seconds' in x for x in m['native_mode_benchmarks']) else 90.
        for arm in ('S1','S2'):
            previous=None;done=0
            for segment in range(8):
                s,h=state();remaining=410-done;return_seconds=return_reserve_seconds(410,1820000,accepted['measured_return_bytes_per_second'])
                needed=remaining*forecast+return_seconds+180;ticket=min(21600,max(3600,math.ceil(needed*1.3/300)*300));raws=math.ceil(needed/21600)+(math.ceil(410*forecast/21600) if arm=='S1' else 0)
                budget_cpu(needed+(410*forecast if arm=='S1' else 0),raws,ticket,h['search_actual_acceptance']);s,h=state()
                cfg={'ticket_seconds':ticket,'return_reserve_seconds':return_seconds,'output_folder':(folder/('native-'+arm)).relative_to(ROOT).as_posix(),
                    'expected_growth_bytes':2107575327,'schedule':h['search_schedule'],'candidate_id':arm}
                if previous:cfg['previous_run']=previous
                if arm=='S2':cfg['analysis_inputs']={a:h['search_completed'][a]['series'] for a in ('S0','S1')}
                h['evaluation_job_configurations']['search_native']=cfg;h.update(status='search_evaluation',active_stage='native_'+arm,next_action='Finish fixed410slots per S0/S1/S2; shared new leaf/prior/budget, weights only differ; no PPO yet');s['current_phase']='HS2_SEARCH_'+arm;save(s)
                index+=1;run_script(FOLDER,index,'scripts/hs2_evaluation_job.py',['search_native'],ticket,end)
                s,h=state();rid=h['last_evaluation_run_id'];m=read_json(ROOT/'runs'/rid/'metrics.json');assert m['candidate_id']==arm and m['series_returned']>done
                assert m['summary']['errors']==0 and m['summary']['invalid_actions']==0 and m['summary']['internal_random_fallbacks']==0
                if m['complete']:
                    out=ROOT/cfg['output_folder'];h['search_completed'][arm]={'run_id':rid,'metrics':ref(out/'metrics.json'),'series':ref(out/'series.jsonl')};save(s);break
                previous=rid;done=m['series_returned'];forecast=max(forecast,m['summary']['series_seconds_total']/done)
            else:raise RuntimeError('Original fixed410slots unfinished after eight segments; retain and resume original source')
        result=read_json(folder/'native-S2/SEARCH_COMPARISON_RESULTS.json');assert result['complete'] and result['actual_BO3']==1230
        s,h=state();h['search_result']=ref(folder/'native-S2/SEARCH_COMPARISON_RESULTS.json');h.update(status='search_promising' if result['search_promising_gate_passed'] else 'search_not_supported',
            active_stage='search_stage_complete',next_action='Freeze expanded T0/T1 endpoints each+163840 and perform only necessary actual on-policy/distillation difference' if result['search_promising_gate_passed'] else 'Report complete fixed search comparison; original conditional route stopped for lack of support',PPO_training_admitted=False)
        s['current_phase']='HS2_SEARCH_COMPLETE';save(s);atomic_json(FOLDER/'COMPLETE.json',{'at':utcnow(),'prediction_result':h['prediction_test_result'],'search_result':h['search_result'],'PPO_credit':0,'no_champion_or_submission':True})
    except BaseException as exc:
        atomic_json(FOLDER/'STOPPED.json',{'at':utcnow(),'type':type(exc).__name__,'reason':str(exc)[:1500],'all_actual_progress_fees_and_original_outcomes_retained':True});raise


def model_ref(h):return h['models'][read_json(ROOT/h['prediction_selection']['path'])['selected_variant']]['model']


def main():
    program=Path(sys.argv[1]).resolve();assert program==FOLDER/'FROZEN_PROGRAM.json'
    config=read_json(program)
    for binding in config['sources']:assert sha256(ROOT/binding['path'])==binding['sha256']
    assert read_json(ROOT/config['principal_reclaim']['path'])['sole_local_dispatch_reclaimed']
    s,h=state();assert not h.get('finite_prediction_sequence') and not s['active_run_id'] and not (ROOT/'research/autonomy/job.lock').exists()
    assert h['models']['small'] and h['models']['large'] and not h['PPO_training_admitted']
    identity={'pid':os.getpid(),'created':psutil.Process().create_time(),'program':ref(program),'deadline_unix':config['deadline_unix'],'controller_thread_id':s['controller_thread_id']}
    h['finite_prediction_sequence']=identity;atomic_json(FOLDER/'process.json',identity);save(s)
    try:continue_route()
    finally:
        s,h=state()
        if h.get('finite_prediction_sequence',{}).get('pid')==os.getpid():
            h.setdefault('closed_finite_prediction_sequences',[]).append({**identity,'closed_at':utcnow(),'result':'completed' if (FOLDER/'COMPLETE.json').exists() else 'stopped_with_original_progress'})
            h['finite_prediction_sequence']=None;save(s)


if __name__=='__main__':main()
