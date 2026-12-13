"""Same-chat finite data -> real GPU difference -> large/small pretraining."""
from pathlib import Path
import copy,hashlib,json,math,os,subprocess,sys,time
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob

SP=ROOT/'research/autonomy/state.json';PP=ROOT/'research/autonomy/policy.json';LP=ROOT/'research/autonomy/latest-continuation.json'
BASE=ROOT/'research/autonomy/activations/HS2-scale-prediction-20261116'
MATH_FILES=['ptcg_lab/hs2_model.py','ptcg_lab/hs2_features.py','ptcg_lab/hs2_examples.py','ptcg_lab/hs2_supervision.py',
 'ptcg_lab/hs2_checkpoint.py','ptcg_lab/hs2_predictor.py','ptcg_lab/learned_hand.py','ptcg_lab/hand_belief.py',
 'ptcg_lab/hs1_prediction.py','scripts/hs2_prediction_worker.py','scripts/hs1_prediction_worker.py']


def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}


def state():
    s=read_json(SP);h=s['forward_phases']['HS2'];assert s['controller_thread_id']==h['controller_thread_id']=='00000000-0000-0000-0000-30dcab3ff823'
    assert h['status'] not in ('paused','superseded','closed');return s,h


def save(s):
    s['updated_at']=utcnow();s['next_action']=s['forward_phases']['HS2']['next_action'];atomic_json(SP,s);latest=read_json(LP);latest.update(at=utcnow(),HS2=s['forward_phases']['HS2'],current_phase=s['current_phase'],next_action=s['forward_phases']['HS2']['next_action'],budget_snapshot=s['budget_used']);atomic_json(LP,latest)


def run_script(folder,index,script,args,seconds,end):
    assert time.time()+seconds+60<end
    owner=KillOnCloseJob()
    try:
        with (folder/f'{index:02}-{Path(script).stem}.stdout.log').open('wb') as out,(folder/f'{index:02}-{Path(script).stem}.stderr.log').open('wb') as err:
            child=subprocess.Popen([str(ROOT/'.venv/Scripts/python.exe'),'-X','utf8','-u','-B',str(ROOT/script),*args],cwd=ROOT,stdout=out,stderr=err);owner.assign(child.pid)
            until=time.monotonic()+seconds+60;last_commit=None
            print({'event':'bounded_stage_started','script':script,'pid':child.pid,'ticket_seconds':seconds},flush=True)
            while True:
                remaining=until-time.monotonic()
                if remaining<=0:raise subprocess.TimeoutExpired(child.args,seconds+60)
                try:code=child.wait(timeout=min(10,remaining));break
                except subprocess.TimeoutExpired:
                    # Emit only newly completed full recovery ACKs. This keeps
                    # the managed terminal informative without a heartbeat,
                    # extra SSH, another controller or fabricated progress.
                    s=read_json(SP);rid=s.get('active_run_id')
                    latest=ROOT/'runs'/rid/'prediction-recovery/latest.json' if rid else None
                    if latest is not None and latest.exists():
                        value=read_json(latest);bundle=value['checkpoint_bundle'];key=(rid,bundle['generation'])
                        if key!=last_commit:
                            print({'event':'full_recovery_ACK','run_id':rid,'generation':bundle['generation'],
                                'optimizer_steps':bundle['descriptor']['optimizer_steps'],'epoch':bundle['descriptor']['epoch'],
                                'cursor':bundle['descriptor']['cursor']},flush=True);last_commit=key
        assert code==0,'Original bounded job failed; retain source/fees and recover its actual terminal state before another heavy job'
    finally:owner.close()


def amend(folder,kind,remaining_seconds,raws,ticket,evidence):
    s,h=state();p=read_json(PP);assert not s['active_run_id'];budget=max(ticket,remaining_seconds*1.3);field='GPU' if kind=='gpu' else 'CPU'
    old={'phase_hours':h[field+'_hours_max'],'project_hours':p['budget'][kind+'_job_wall_hours_max'],'project_research_raw':p['budget']['executed_research_experiments_max']}
    h[field+'_hours_max']=max(h[field+'_hours_max'],math.ceil(h[field+'_seconds_charged']/3600+budget/3600))
    reserve=8 if kind=='gpu' else 12;p['budget'][kind+'_job_wall_hours_max']=max(p['budget'][kind+'_job_wall_hours_max'],math.ceil(s['budget_used'][kind+'_job_wall_hours']+budget/3600+reserve))
    p['budget']['executed_research_experiments_max']=max(p['budget']['executed_research_experiments_max'],s['budget_used']['executed_research_experiments']+math.ceil(raws*1.3)+6)
    p['execution']['forward_phase_overrides']['HS2'].update(GPU_hours_max=h['GPU_hours_max'],CPU_hours_max=h['CPU_hours_max'],raw_limits=h['raw_limits'])
    path=folder/f'budget-{len(h["budget_amendments"])+1:03}.json';atomic_json(path,{'at':utcnow(),'authority':h['authority'],'measured_remaining_seconds':remaining_seconds,'minimum_new_ticket_seconds':ticket,'before':old,
        'after':{'phase_hours':h[field+'_hours_max'],'project_hours':p['budget'][kind+'_job_wall_hours_max'],'project_research_raw':p['budget']['executed_research_experiments_max']},'evidence':evidence,'remaining_need_plus30pct':True,'all_old_costs_deadlines_and_final8GPU12CPU6raw_retained':True});h['budget_amendments'].append(ref(path));atomic_json(PP,p);save(s)


def adopt_data(folder):
    s,h=state();assert not s['active_run_id'] and not (ROOT/'research/autonomy/job.lock').exists();rid=h['last_data_run_id'];run=ROOT/'runs'/rid;attempt=read_json(run/'attempts.json');assert attempt[0]['result']=='completed' and attempt[0]['exit_code']==0
    terminal=read_json(run/'remote-terminal.json');assert terminal['terminal'] and terminal['properties']['ExecMainStatus']=='0';metrics=read_json(run/'metrics.json');assert metrics['complete'] and metrics['minimum_10000_distinct_training_BO3_qualified']
    output=ROOT/h['prepare_configuration']['output_folder'];index=read_json(output/'index.json');rows=[v for v in index['sources'] if v['status']=='aligned' and v['summary']['training_frames']>0];train=[v for v in rows if v['partition']=='train'];validation=[v for v in rows if v['partition']=='validation'];test=[v for v in index['sources'] if v['status']=='reserved_test_public_hash_only']
    assert len(train)>=10000 and len(validation)>=720 and len(test)>=720;protected=set(read_json(ROOT/h['data_roster']['path'])['protected_IDs']);assert not protected.intersection(v['episode_id'] for v in rows+test)
    digests=[v['public_trajectory_sha256'] for v in rows+test];assert len(digests)==len(set(digests));assert all(not v.get('private_hand_or_outcome_labels_extracted') for v in test)
    h['complete_data_index']=ref(output/'index.json');h['training_deck_prior']=ref(output/'TRAIN_DECK_PRIOR_FROZEN.json');h['data_preparation_complete']={'run_id':rid,'metrics':ref(run/'metrics.json'),'actual_qualified_training_BO3':len(train),'actual_validation_BO3':len(validation),'reserved_test_BO3':len(test),'scientific_optimizer_steps':0}
    prior=read_json(output/'TRAIN_DECK_PRIOR_FROZEN.json');catalog=read_json(ROOT/'ptcg_lab/public_cg/metadata.json');ids=sorted({v['cardId'] for v in catalog['cards']}|{c for v in prior['decks'] for c in v['cards']})
    from ptcg_lab.hs2_model import OrderedHandOutcomeModel
    model=OrderedHandOutcomeModel(len(ids)+2);parameters=sum(t.numel() for t in model.parameters());assert 1000000<=parameters<=3000000;del model
    maths=[ref(ROOT/name) for name in MATH_FILES]
    protocol={'at':utcnow(),'schema':'HS2_fixed_matched_prediction_v1','authority':h['authority'],'data_index':h['complete_data_index'],'training_prior':h['training_deck_prior'],
        'training_BO3':len(train),'validation_BO3':len(validation),'reserved_test_BO3':len(test),'card_ids':ids,'large_parameters':parameters,'small_parameters':117412,
        'epochs_fixed':5,'seeds':{'training':2026111701,'validation':2026111702,'model':2026111704},'optimizer':{'name':'AdamW','lr':3e-4,'betas':[.9,.999],'eps':1e-8,'weight_decay':.01},
        'one_complete_BO3_per_successful_optimizer_step':True,'same_order_candidates_labels_loss_and_raw_public_permissions':True,'fresh_model_and_optimizer_initialization_each_variant':True,
        'model_kind_selection':'Lowest validation composite among both independently validation-selected variants; ties prefer117412parameter model; freeze before heldout targets',
        'validation_composite':'handNLL/log16 + WDLNLL/log3; earlier epoch tie','CPU_root_predictor_p99_limit_seconds':.25,
        'CPU_GPU_probability_selected_logp_value_tolerance':1e-4,'cold_nextstep_tolerance':5e-6,'test_target_access_before_selection':False,
        'historical_reference_model':s['forward_phases']['HS1']['prediction_models']['history']['model'],'test_minimum_eligible_complete_BO3':720,
        'quality_gates_inherit_original_HS1_without_relaxation':True,'training_source_hashes':maths,'optimizer_steps_at_protocol_freeze':0}
    path=BASE/'MODEL_PROTOCOL_FROZEN.json';assert not path.exists();atomic_json(path,protocol);h['model_protocol']=ref(path);h['training_source_hashes']=maths
    h['cache_binding']={'schema':'HS2_shared_public_private_examples_v1','training_prior':h['training_deck_prior'],'card_ids':ids,'feature_sources':[v for v in maths if v['path'] in ('ptcg_lab/hs2_examples.py','ptcg_lab/hs2_features.py','ptcg_lab/hand_belief.py','ptcg_lab/learned_hand.py')]}
    # Forecast from actual compressed one-BO3 tensor cache, actual source frame
    # counts and a full8h segment's bounded recovery-state growth.
    sample=read_json(BASE/'MATCHED_SMALL_FORWARD_AND_CACHE_PASSED.json');frames=sum(v['summary']['training_frames'] for v in rows);cache_bytes=sample['actual_cache_compressed_bytes']/sample['actual_frames']*frames
    before=read_json(run/'PREUPLOAD_CAPACITY_ADMISSION.json');base_profile=read_json(ROOT/h['data_storage_profile']['path']);growth=cache_bytes+8*3600/400*128*2**20+2*2**30
    hard=math.ceil((before['workspace_bytes']+h['prepare_configuration']['expected_growth_bytes']+growth*1.3)/(8*2**30))*8*2**30;profile={**base_profile,'hard_max_bytes':hard,'warning_bytes':hard-8*2**30,'allowed_cases':['HS2_gpu_profile','HS2_train_large','HS2_train_small','HS2_test'],'scope':'HS2 predictor resident input cache, exact selected GPU4-7 models and frozen CPU evaluation only; old global/data profiles retained'}
    profile_path=BASE/'HS2_PREDICTION_STORAGE_PROFILE.json';atomic_json(profile_path,profile);h['prediction_storage_profile']=ref(profile_path)
    selected=sorted((v for v in train if 256<=v['summary']['training_frames']<=2048),key=lambda v:(-v['summary']['training_frames'],hashlib.sha256(('HS2-profile|'+v['episode_id']).encode()).hexdigest()))[:2];assert len(selected)==2
    h['model_job_configurations']={'profile':{'variant':'profile','ticket_seconds':1800,'return_reserve_seconds':900,'output_folder':BASE.relative_to(ROOT).as_posix()+'/gpu-profile-001','profile_episode_ids':[v['episode_id'] for v in selected],
        'training_source_hashes':maths,'cache_binding':h['cache_binding'],'expected_growth_bytes':2**30}}
    h.update(status='GPU_difference_profile',active_stage='GPU_new_predictor_difference',next_action='One real both-structure GPU/CPU parity, two cold points and timing difference; reuse original D/native/environment/ACK evidence; then large first and matched small full big data')
    s['current_phase']='HS2_PREDICTOR_GPU_DIFFERENCE';save(s);atomic_json(folder/'DATA_QUALIFIED_AND_MODEL_PROTOCOL_FROZEN.json',{'at':utcnow(),'data':h['data_preparation_complete'],'model_protocol':h['model_protocol'],'large_parameters':parameters,'same_complete_big_split_for_both_models':True,'storage_growth_estimate_bytes':growth})


def main():
    program=Path(sys.argv[1]).resolve();assert program.is_relative_to(ROOT);config=read_json(program);folder=program.parent;end=config['deadline_unix']
    for binding in config['sources']:assert sha256(ROOT/binding['path'])==binding['sha256']
    s,h=state();assert not h.get('finite_prediction_sequence');identity={'pid':os.getpid(),'created':psutil.Process().create_time(),'program':ref(program),'deadline_unix':end,'controller_thread_id':s['controller_thread_id']};h['finite_prediction_sequence']=identity;atomic_json(folder/'process.json',identity);save(s);index=0
    try:
        source=config['data_source'];process=psutil.Process(source['pid']);assert abs(process.create_time()-source['created'])<.001
        while process.is_running():
            assert time.time()<end;state()
            try:process.wait(timeout=10)
            except psutil.TimeoutExpired:continue
        for segment in range(4):
            s,h=state();assert not s['active_run_id'] and not (ROOT/'research/autonomy/job.lock').exists();metrics=read_json(ROOT/'runs'/h['last_data_run_id']/'metrics.json')
            if metrics['complete']:break
            assert metrics['processed_BO3']>0;cfg=dict(h['prepare_configuration']);cfg['output_folder']=BASE.relative_to(ROOT).as_posix()+f'/prepare-summary-resume-{segment+1:03}';h['prepare_configuration']=cfg;save(s)
            amend(folder,'cpu',cfg['ticket_seconds'],0,cfg['ticket_seconds'],ref(ROOT/'runs'/h['last_data_run_id']/'metrics.json'));index+=1;run_script(folder,index,'scripts/hs2_cpu_job.py',[],cfg['ticket_seconds'],end)
        else:raise RuntimeError('Original fixed roster still incomplete after four bounded preparation continuations')
        adopt_data(folder);s,h=state();amend(folder,'gpu',1800,0,1800,ref(BASE/'INITIAL_CPU_INFERENCE_FEASIBILITY.json'));index+=1;run_script(folder,index,'scripts/hs2_model_job.py',['profile'],1800,end)
        s,h=state();rid=h['last_engineering_run_id'];profile=read_json(ROOT/'runs'/rid/'metrics.json');assert profile['accepted'] and profile['complete'];h['real_GPU_difference_acceptance']={'run_id':rid,'metrics':ref(ROOT/'runs'/rid/'metrics.json')};h['predictive_training_admitted']=True;h['GPU_uuid']=profile['GPU_uuid'];h['models']={};save(s)
        for kind in ('large','small'):
            for segment in range(8):
                s,h=state();assert not s['active_run_id'];protocol=read_json(ROOT/h['model_protocol']['path']);timing=profile['models'][kind];n=protocol['training_BO3'];v=protocol['validation_BO3'];steps=h.get('model_progress',{}).get(kind,{}).get('optimizer_steps',0)
                frames=read_json(ROOT/h['complete_data_index']['path'])['sources'];mean_frames=sum(x['summary']['training_frames'] for x in frames if x['status']=='aligned' and x['partition']=='train')/n;ratio=mean_frames/timing['actual_frames']
                cold_prepare=profile['models']['large']['prepare_seconds'] if kind=='large' else timing['prepare_seconds'];remaining=max(0,5*n-steps)*max(timing['train_BO3_seconds'])*ratio+max(0,n-steps)*cold_prepare*ratio+5*v*timing['evaluation_BO3_seconds']*ratio
                remaining=remaining*1.10+1200;ticket=min(28800,max(3600,math.ceil(remaining*1.3/300)*300));s,h=state();h['raw_limits']['training']=max(h['raw_limits']['training'],len(h['training_run_ids'])+1+(1 if kind=='large' else 0));save(s)
                amend(folder,'gpu',remaining,math.ceil(remaining/28800)+2,ticket,h['real_GPU_difference_acceptance']);s,h=state()
                cfg={'variant':kind,'gpu_uuid':h['GPU_uuid'],'ticket_seconds':ticket,'return_reserve_seconds':600,'output_folder':BASE.relative_to(ROOT).as_posix()+'/prediction/'+kind,'training_source_hashes':h['training_source_hashes'],'cache_binding':h['cache_binding'],'expected_growth_bytes':int(ref_bytes(h))}
                prior=h.get('model_progress',{}).get(kind)
                if prior:
                    local=read_json(ROOT/'runs'/prior['run_id']/'prediction-recovery/latest.json');bundle=local['checkpoint_bundle'];full=local['full_state'];source=ROOT/full['path'];assert sha256(source)==full['sha256'];remote=h['GPU_uuid']
                    cfg.update(previous_run=prior['run_id'],resume=full,HS2_resident_inputs=[{'kind':'latest_original_scientific_predictor_state','path':full['path'],'source':'/srv/storage4/project_user/ptcg-hybrid-v3/jobs/'+prior['run_id']+'/prediction-checkpoints/'+f"{bundle['generation']:06}.pt",'bytes':source.stat().st_size,'sha256':full['sha256']}])
                h['model_job_configurations'][kind]=cfg;h.update(status='prediction_training',active_stage='train_'+kind,next_action='Finish exactlyfiveepochs for both matched big-data models; validate/select before any test targets');s['current_phase']='HS2_PREDICTION_'+kind.upper();save(s)
                index+=1;run_script(folder,index,'scripts/hs2_model_job.py',[kind],ticket,end);s,h=state();rid=h['last_training_run_id'];metrics=read_json(ROOT/'runs'/rid/'metrics.json');assert metrics['variant']==kind and metrics['optimizer_steps']>steps and metrics['two_complete_recovery_points_preserved'];h.setdefault('model_progress',{})[kind]={'run_id':rid,'optimizer_steps':metrics['optimizer_steps'],'metrics':ref(ROOT/'runs'/rid/'metrics.json')}
                if metrics['complete']:
                    assert metrics['epochs_completed']==5 and metrics['optimizer_steps']==5*n and metrics['distinct_successfully_optimized_training_BO3']==n
                    assert min(metrics['distinct_hand_gradient_training_BO3'],metrics['distinct_value_gradient_training_BO3'])>=10000,'Actual per-head gradient source count below10000; keep heldout labels sealed and expand legal training data'
                    out=ROOT/cfg['output_folder'];h['models'][kind]={'run_id':rid,'model':ref(out/'selected-model.pt'),'complete_selected_state':ref(out/'selected-complete-state.pt'),'metrics':ref(out/'metrics.json'),'selected_epoch':metrics['selected_epoch'],'composite':metrics['selected_validation_composite'],'training_class_prior':metrics['BO3_balanced_training_class_prior']};save(s);break
                save(s)
            else:raise RuntimeError('Fixed fiveepochs incomplete after eight bounded same-model segments; original positive state preserved')
        s,h=state();assert h['models']['small']['training_class_prior']==h['models']['large']['training_class_prior'];chosen=min(('small','large'),key=lambda k:(h['models'][k]['composite'],0 if k=='small' else 1));selection={'at':utcnow(),'selected_variant':chosen,'models':{k:h['models'][k]['model'] for k in ('small','large')},'historical_model':read_json(ROOT/h['model_protocol']['path'])['historical_reference_model'],'model_choice':'Validation composite only, smaller variant tie; no test targets opened','training_class_prior':h['models'][chosen]['training_class_prior'],'model_protocol':h['model_protocol']};selected_path=BASE/'MODEL_SELECTION_BEFORE_TEST.json';atomic_json(selected_path,selection);h['prediction_selection']=ref(selected_path);h.update(status='models_complete_awaiting_frozen_test',active_stage='both_fiveepoch_models_complete',next_action='Run original frozen800BO3 blind predictor test after validation selection; new search only if selected predictor passes unchanged quality and timing gates');save(s)
        atomic_json(folder/'MODELS_COMPLETE.json',{'at':utcnow(),'selection':h['prediction_selection'],'models':h['models'],'no_PPO_or_champion_or_submission':True})
        post=BASE/'POST_PREDICTION_PROGRAM_READY.json'
        if post.exists():
            binding=read_json(post)['program'];assert sha256(ROOT/binding['path'])==binding['sha256'];index+=1;run_script(folder,index,binding['path'],[],int(max(60,end-time.time()-120)),end)
        else:atomic_json(folder/'NEXT_STAGE_PENDING.json',{'at':utcnow(),'reason':'Frozen test driver not yet registered; preserve both completed models and do not open heldout targets implicitly'})
    except BaseException as exc:
        atomic_json(folder/'STOPPED.json',{'at':utcnow(),'type':type(exc).__name__,'reason':str(exc)[:1500],'all_original_results_fees_failures_and_latest_positive_states_preserved':True});raise


def ref_bytes(h):
    profile=read_json(ROOT/h['real_GPU_difference_acceptance']['metrics']['path'])['models']['large'];ratios=[profile['compressed_cache_bytes']/profile['actual_frames']]
    ratios.extend(v['compressed_cache_bytes']/v['frames'] for v in profile['extra_throughput_sources']);index=read_json(ROOT/h['complete_data_index']['path']);frames=sum(v['summary']['training_frames'] for v in index['sources'] if v['status']=='aligned')
    return max(ratios)*frames*1.3+8*3600/400*128*2**20+2**30


if __name__=='__main__':main()
