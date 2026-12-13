"""Continue only qualified latest original positive predictor states."""
from pathlib import Path
import math,os,sys,time
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from scripts.hs2_prediction_sequence import state,save,ref,amend,ref_bytes,run_script
BASE=ROOT/'research/autonomy/activations/HS2-scale-prediction-20261116'


def main():
    program=Path(sys.argv[1]).resolve();assert program.is_relative_to(ROOT);config=read_json(program);folder=program.parent;end=config['deadline_unix']
    for binding in config['sources']:assert sha256(ROOT/binding['path'])==binding['sha256']
    s,h=state();assert not h.get('finite_prediction_sequence') and not s['active_run_id'] and not s['active_job']
    assert h['predictive_training_admitted'] and not h['PPO_training_admitted']
    accepted=read_json(ROOT/config['original_recovery_acceptance']['path']);assert accepted['accepted_latest_complete_original_state']
    assert h['model_progress']['large']['optimizer_steps']==accepted['optimizer_steps']
    original=read_json(ROOT/config['original_remote_terminal']['path']);assert original['terminal'] and not original['owned_cgroup_PIDs']
    profile=read_json(ROOT/h['real_GPU_difference_acceptance']['metrics']['path']);assert profile['complete'] and profile['accepted']
    identity={'pid':os.getpid(),'created':psutil.Process().create_time(),'program':ref(program),'deadline_unix':end,'controller_thread_id':s['controller_thread_id']}
    h['finite_prediction_sequence']=identity;atomic_json(folder/'process.json',identity);save(s);index=0
    try:
        for kind in ('large','small'):
            s,h=state()
            if kind in h.get('models',{}):continue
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


if __name__=='__main__':main()
