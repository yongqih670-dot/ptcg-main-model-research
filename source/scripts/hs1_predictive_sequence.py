"""Finite serial predictor stage owned by the existing primary controller.

This is a fixed experiment driver, not a new research agent or scheduler.
It waits for one identity-bound preparation, runs the new CPU model delta,
trains two fixed ablations, seals validation selection, tests once, and stops.
"""
from pathlib import Path
import copy,math,os,subprocess,sys,time
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob

SP=ROOT/'research/autonomy/state.json';LP=ROOT/'research/autonomy/latest-continuation.json';PP=ROOT/'research/autonomy/policy.json'


def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}


def save(state):
    state['updated_at']=utcnow();atomic_json(SP,state);latest=read_json(LP)
    latest.update(at=utcnow(),HS1=state['forward_phases']['HS1'],budget_snapshot=state['budget_used'],
        current_phase=state['current_phase'],next_action=state['forward_phases']['HS1']['next_action'])
    atomic_json(LP,latest)


class Sequence:
    def __init__(self,program):
        self.program=program;self.config=read_json(program);self.folder=program.parent
        self.end=time.time()+self.config['hard_wall_seconds'];self.child=None;self.number=0
        for binding in self.config['source_files']:
            assert sha256(ROOT/binding['path'])==binding['sha256'],'Frozen sequence source changed: '+binding['path']
        self.identity={'pid':os.getpid(),'created':psutil.Process().create_time(),'program':ref(program),
            'deadline_unix':self.end,'sole_controller_thread_id':self.config['controller_thread_id']}
        atomic_json(self.folder/'process.json',self.identity)
        state=read_json(SP);phase=state['forward_phases']['HS1'];assert state['controller_thread_id']==phase['controller_thread_id']==self.config['controller_thread_id']
        assert not phase.get('predictive_finite_sequence');phase['predictive_finite_sequence']=self.identity;save(state)

    def check(self):
        assert time.time()<self.end-90,'Finite predictor sequence closing window reached'
        state=read_json(SP);assert state['controller_thread_id']==self.config['controller_thread_id']
        return state,state['forward_phases']['HS1']

    def await_preparation(self):
        expected=self.config['wait_for_run'];run=ROOT/'runs'/expected
        while True:
            state,phase=self.check()
            if state['active_run_id'] is None:break
            assert state['active_run_id']==expected,'Another operation owns the project lock'
            identity=state['active_job'];process=psutil.Process(identity['pid'])
            assert abs(process.create_time()-identity['created'])<.01,'Original preparation identity differs'
            time.sleep(15)
        attempts=read_json(run/'attempts.json');assert attempts[-1]['result']=='completed' and attempts[-1]['exit_code']==0
        metrics=read_json(ROOT/self.config['prepared_folder']/'metrics.json');assert metrics['complete'] and metrics['alignment_admission_passed']
        index=ROOT/self.config['prepared_folder']/'index.json';phase['pretrain_preparation_complete']={'run_id':expected,'metrics':ref(index.parent/'metrics.json'),'index':ref(index)}
        phase['prediction_job_configurations']={};phase['active_stage']='prediction_CPU_difference';phase['next_action']='One CPU predictor recovery/throughput delta; then two fixed five-epoch ablations and once-only selected-model test'
        phase['status']='prediction_engineering';state['current_phase']='HS1_PREDICTION_ENGINEERING';save(state)

    def run(self,operation,setting):
        state,phase=self.check();assert not state['active_run_id'] and not state['active_job']
        assert time.time()+setting['ticket_seconds']+60<self.end,'New job cannot fit the original finite sequence window'
        phase['prediction_job_configurations'][operation]=copy.deepcopy(setting);save(state)
        self.number+=1;stem=f'{self.number:02}-{operation}';command=[str(ROOT/'.venv/Scripts/python.exe'),'-X','utf8','-u','-B',str(ROOT/'scripts/hs1_cpu_job.py'),operation,'--seconds',str(setting['ticket_seconds'])]
        control=KillOnCloseJob()
        try:
            with (self.folder/(stem+'.stdout.log')).open('wb') as out,(self.folder/(stem+'.stderr.log')).open('wb') as err:
                self.child=subprocess.Popen(command,cwd=ROOT,stdout=out,stderr=err);control.assign(self.child.pid)
                code=self.child.wait(timeout=setting['ticket_seconds']+60)
            assert code==0,'Predictor operation failed; keep original run, cost and evidence: '+operation
        finally:control.close()
        state,phase=self.check();assert state['active_run_id'] is None and state['active_job'] is None
        role='engineering' if operation=='prediction_profile' else 'evaluation' if operation=='prediction_test' else 'training'
        rid=phase['last_'+role+'_run_id'];run=ROOT/'runs'/rid
        assert read_json(run/'config.json')['operation']==operation
        result=read_json(run/'metrics.json');atomic_json(self.folder/(stem+'.result.json'),{'run_id':rid,'metrics':ref(run/'metrics.json')})
        return rid,result

    def amend(self,remaining_seconds,training_raw_needed,evaluation_raw_needed,evidence):
        state,phase=self.check();assert state['active_run_id'] is None
        policy=read_json(PP);old={'phase_CPU':phase['CPU_hours_max'],'project_CPU':policy['budget']['cpu_job_wall_hours_max'],
            'phase_raw_limits':copy.deepcopy(phase['raw_limits']),'project_research_raw':policy['budget']['executed_research_experiments_max']}
        extra=remaining_seconds*1.3/3600
        phase['CPU_hours_max']=max(phase['CPU_hours_max'],math.ceil(phase['CPU_seconds_charged']/3600+extra))
        phase['combined_hours_max']=phase['CPU_hours_max']+phase['GPU_hours_max']
        policy['budget']['cpu_job_wall_hours_max']=max(policy['budget']['cpu_job_wall_hours_max'],math.ceil(state['budget_used']['cpu_job_wall_hours']+extra+12))
        phase['raw_limits']['training']=max(phase['raw_limits']['training'],len(phase['training_run_ids'])+training_raw_needed)
        phase['raw_limits']['evaluation']=max(phase['raw_limits']['evaluation'],len(phase['evaluation_run_ids'])+evaluation_raw_needed)
        override=policy['execution']['forward_phase_overrides']['HS1']
        override.update(CPU_hours_max=phase['CPU_hours_max'],GPU_hours_max=phase['GPU_hours_max'],
            combined_hours_max=phase['combined_hours_max'],raw_limits=copy.deepcopy(phase['raw_limits']),
            prediction_storage_profile=phase['prediction_storage_profile'])
        ordinary_remaining=math.ceil((training_raw_needed+evaluation_raw_needed)*1.3)
        policy['budget']['executed_research_experiments_max']=max(policy['budget']['executed_research_experiments_max'],state['budget_used']['executed_research_experiments']+ordinary_remaining+6)
        path=self.folder/f'budget-{len(phase["budget_amendments"])+1:03}.json'
        atomic_json(path,{'at':utcnow(),'authority':phase['authority'],'measured_evidence':evidence,'remaining_seconds_before30pct':remaining_seconds,
            'old':old,'new':{'phase_CPU':phase['CPU_hours_max'],'project_CPU':policy['budget']['cpu_job_wall_hours_max'],
            'phase_raw_limits':phase['raw_limits'],'project_research_raw':policy['budget']['executed_research_experiments_max']},
            'final_reserves_unchanged':{'GPU_hours':8,'CPU_hours':12,'research_raw':6},'all_old_costs_failures_tickets_preserved':True})
        phase['budget_amendments'].append(ref(path));atomic_json(PP,policy);save(state)

    def base(self):
        state,phase=self.check()
        return {'data_index':phase['pretrain_preparation_complete']['index'],'training_source_hashes':self.config['training_source_hashes'],
                'return_reserve_seconds':600}

    def execute(self):
        self.await_preparation();base=self.base()
        profile={**base,'case':'HS1_prediction_profile','profile_episode_ids':self.config['profile_episode_ids'],
            'ticket_seconds':1800,'output_folder':self.config['prediction_folder']+'/profile'}
        state,phase=self.check();accepted=phase.get('prediction_profile_acceptance')
        if accepted:
            binding=accepted['metrics'];assert sha256(ROOT/binding['path'])==binding['sha256']
            result=read_json(ROOT/binding['path']);rid=accepted['run_id']
            assert result['training_source_hashes']==self.config['training_source_hashes']
            atomic_json(self.folder/'REUSED_UNCHANGED_CPU_ACCEPTANCE.json',{'at':utcnow(),'accepted':accepted,
                'same_model_optimizer_features_RNG_code':True,'new_engineering_raw':0})
        else:rid,result=self.run('prediction_profile',profile)
        assert result['complete'] and result['accepted'] and result['training_source_hashes']==self.config['training_source_hashes']
        assert len(result['two_cold_points'])==2 and all(r['separate_process_cold_restore'] and r['model_Adam_all_RNG_and_nextstep_exact'] for r in result['two_cold_points'])
        state,phase=self.check();phase['prediction_profile_acceptance']={'run_id':rid,'metrics':ref(ROOT/'runs'/rid/'metrics.json')}
        phase['predictive_training_admitted']=True;phase['active_stage']='supervised_predictor_training';phase['status']='predictor_training'
        phase['next_action']='Train state/history predictors identically for five fixed epochs; choose by validation before opening72test sources'
        state['current_phase']='HS1_SUPERVISED_PREDICTOR_TRAINING';save(state)
        timings=result['throughput_BO3'];den=sum(r['frames'] for r in timings)
        prepare=sum(r['prepare_seconds'] for r in timings)/den;update=sum(r['train_seconds'] for r in timings)/den;evaluate=sum(r['evaluation_seconds'] for r in timings)/den
        rows=read_json(ROOT/base['data_index']['path'])['sources'];train_frames=sum(r['summary']['training_frames'] for r in rows if r['status']=='aligned' and r['partition']=='train')
        val_frames=sum(r['summary']['training_frames'] for r in rows if r['status']=='aligned' and r['partition']=='validation')
        arm_seconds=5*(train_frames*(prepare+update)+val_frames*(prepare+evaluate))+300
        total_steps=5*sum(r['status']=='aligned' and r['partition']=='train' for r in rows)
        remaining_by_variant={}
        for variant in ('state','history'):
            completed=self.config.get('initial_states',{}).get(variant,{}).get('completed_optimizer_steps',0)
            assert 0<=completed<=total_steps
            remaining_by_variant[variant]=(arm_seconds-300)*(1-completed/total_steps)+300
        forecast={'at':utcnow(),'profile':phase['prediction_profile_acceptance'],'train_frames':train_frames,'validation_frames':val_frames,
            'one_fresh_arm_seconds':arm_seconds,'remaining_by_variant_seconds':remaining_by_variant,
            'two_arm_plus_test_seconds':sum(remaining_by_variant.values())+1800,'measured_CPU_seconds_per_frame':{'prepare':prepare,'train':update,'evaluate':evaluate}}
        atomic_json(self.folder/'TRAINING_COST_FORECAST.json',forecast)
        segments=sum(max(1,math.ceil(v/(21600-780))) for v in remaining_by_variant.values())
        self.amend(sum(remaining_by_variant.values())+1800,segments,1,ref(self.folder/'TRAINING_COST_FORECAST.json'))
        for variant in ('state','history'):
            ticket=min(21600,max(1800,math.ceil((remaining_by_variant[variant]+780)*1.3/300)*300))
            setting={**base,'case':'HS1_prediction_train','variant':variant,'ticket_seconds':ticket,
                'output_folder':self.config['prediction_folder']+'/'+variant}
            setting.update(self.config.get('initial_states',{}).get(variant,{}))
            for continuation in range(6):
                rid,metrics=self.run('prediction_'+variant,setting)
                if metrics['complete']:
                    state,phase=self.check();out=ROOT/setting['output_folder'];phase.setdefault('prediction_models',{})[variant]={
                        'run_id':rid,'model':ref(out/'selected-model.pt'),'complete_selected_state':ref(out/'selected-complete-state.pt'),
                        'metrics':ref(out/'metrics.json'),'selected_epoch':metrics['selected_epoch'],
                        'composite':min(m['selection_composite'] for m in metrics['validation_epochs']),
                        'training_class_prior':metrics['BO3_balanced_training_class_prior']}
                    save(state);break
                reliable=read_json(ROOT/'runs'/rid/'prediction-recovery/latest.json')
                setting.update(resume=reliable['full_state'],previous_run=rid)
                # A new finite continuation is admitted prospectively. Original
                # Adam/RNG/cursor state and all positive steps are retained.
                remaining=max(600,arm_seconds*(1-metrics['optimizer_steps']/(5*sum(r['status']=='aligned' and r['partition']=='train' for r in rows))))
                self.amend(remaining+1800,1,1,ref(ROOT/'runs'/rid/'metrics.json'))
            else:raise RuntimeError('Six bounded continuations did not finish the fixed predictor; preserve latest state and stop')
        state,phase=self.check();models=phase['prediction_models'];assert set(models)=={'state','history'}
        assert all(abs(a-b)<1e-14 for a,b in zip(models['state']['training_class_prior'],models['history']['training_class_prior']))
        selected=min(models,key=lambda v:(models[v]['composite'],models[v]['selected_epoch'],v!='state'))
        selection={'at':utcnow(),'selected_variant':selected,'models':{v:r['model'] for v,r in models.items()},
            'validation':{v:{k:r[k] for k in ('selected_epoch','composite','metrics')} for v,r in models.items()},
            'training_class_prior':models['state']['training_class_prior'],'diagnostics':self.config['diagnostics'],
            'test_manifest':self.config['test_manifest'],'test_targets_not_opened':True,'selection_rule':'Min validation composite; tie earlier epoch then state-only'}
        path=self.folder/'MODEL_SELECTION_BEFORE_TEST.json';atomic_json(path,selection);phase['prediction_selection']=ref(path)
        phase['active_stage']='once_only_predictor_test';phase['status']='predictor_test';phase['next_action']='Open fixed72 predictor test after sealed validation selection; no sample/epoch adjustment from test'
        state['current_phase']='HS1_PREDICTOR_TEST';save(state)
        test={**base,'case':'HS1_prediction_test','ticket_seconds':1800,'output_folder':self.config['prediction_folder']+'/test',
            'test_manifest':self.config['test_manifest'],'selection':ref(path),'models':selection['models'],'minimum_aligned_test_BO3':65}
        self.amend(1800,0,1,ref(path));rid,metrics=self.run('prediction_test',test)
        assert metrics['complete'],'Original fixed predictor test did not complete; do not choose another model from partial test'
        state,phase=self.check();phase['prediction_test_result']={'run_id':rid,'metrics':ref(ROOT/'runs'/rid/'metrics.json')}
        phase['active_stage']='prediction_stage_complete';phase['status']='prediction_passed' if metrics['prediction_admission_passed'] else 'prediction_hypothesis_not_supported'
        phase['next_action']='Implement accepted frozen-D search difference and fixed S0/S1/S2 comparison; no PPO admission yet' if metrics['prediction_admission_passed'] else 'Predictor failed the frozen admission; stop this conditional route and report the full result without search/PPO'
        phase['PPO_training_admitted']=False;state['current_phase']='HS1_PREDICTION_STAGE_COMPLETE';save(state)
        atomic_json(self.folder/'COMPLETE.json',{'at':utcnow(),'test':phase['prediction_test_result'],'prediction_passed':metrics['prediction_admission_passed'],
            'no_PPO_or_champion_or_submission':True,'next_action':phase['next_action']})


def main():
    program=Path(sys.argv[1]).resolve();assert program.is_relative_to(ROOT)
    driver=Sequence(program)
    try:driver.execute()
    except BaseException as exc:
        atomic_json(driver.folder/'STOPPED.json',{'at':utcnow(),'type':type(exc).__name__,'reason':str(exc)[:1000],
            'old_runs_costs_and_complete_checkpoints_preserved':True,'no_automatic_parent_restart':True})
        raise


if __name__=='__main__':main()
