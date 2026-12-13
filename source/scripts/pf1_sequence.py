"""One finite local PF1 controller: fixed S3/S4 training, evaluation, report."""
from pathlib import Path
import copy,json,math,os,shutil,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import psutil
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob
BASE=ROOT/'research/autonomy/activations/PF1-prediction-input-20261118';SP=ROOT/'research/autonomy/state.json';LP=ROOT/'research/autonomy/latest-continuation.json'

def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}
def state():
    s=read_json(SP);return s,s['forward_phases']['PF1']
def save(s):
    s['updated_at']=utcnow();atomic_json(SP,s);l=read_json(LP);l.update(at=utcnow(),current_phase=s['current_phase'],PF1=s['forward_phases']['PF1'],active_run_id=s['active_run_id'],active_job_identity=s['active_job'],budget_snapshot=s['budget_used'],next_action=s.get('next_action'));atomic_json(LP,l)

def amend_needed(kind,remaining_seconds,remaining_raw):
    s,h=state();p=read_json(ROOT/'research/autonomy/policy.json');used=h[kind+'_seconds_charged'];limit=math.ceil((used+remaining_seconds*1.3)/3600);field='gpu' if kind=='GPU' else 'cpu';changed=False;before={'phase_hours':h[kind+'_hours_max'],'project_hours':p['budget'][field+'_job_wall_hours_max'],'raw_limits':copy.deepcopy(h['raw_limits'])}
    if limit>h[kind+'_hours_max']:h[kind+'_hours_max']=limit;changed=True
    required=math.ceil(s['budget_used'][field+'_job_wall_hours']+remaining_seconds*1.3/3600+(8 if field=='gpu' else 12))
    if required>p['budget'][field+'_job_wall_hours_max']:p['budget'][field+'_job_wall_hours_max']=required;changed=True
    role='training' if kind=='GPU' else 'evaluation';raw_need=len(h[role+'_run_ids'])+remaining_raw
    if raw_need>h['raw_limits'][role]:h['raw_limits'][role]=raw_need;changed=True
    research_need=s['budget_used']['executed_research_experiments']+remaining_raw+6
    if research_need>p['budget']['executed_research_experiments_max']:p['budget']['executed_research_experiments_max']=research_need;changed=True
    if changed:
        h['combined_hours_max']=h['GPU_hours_max']+h['CPU_hours_max'];p['execution']['forward_phase_overrides']['PF1'].update(GPU_hours_max=h['GPU_hours_max'],CPU_hours_max=h['CPU_hours_max'],raw_limits=h['raw_limits'])
        path=BASE/('FORWARD_'+kind+'_'+str(time.time_ns())+'.json');atomic_json(path,{'at':utcnow(),'authority':h['authority'],'measured_remaining_seconds':remaining_seconds,'remaining_raw':remaining_raw,'remaining_need_plus30pct':True,'before':before,'after':{'phase_hours':h[kind+'_hours_max'],'project_hours':p['budget'][field+'_job_wall_hours_max'],'raw_limits':h['raw_limits']},'final8GPU12CPU6raw_and_old_fees_retained':True});h['budget_amendments'].append(ref(path));atomic_json(ROOT/'research/autonomy/policy.json',p);save(s)

def run_job(key,outer):
    assert time.time()<outer-120
    s,h=state();assert not s['active_run_id'] and not s['active_job'];owner=KillOnCloseJob()
    with (BASE/(key+'-launcher.stdout')).open('xb') as out,(BASE/(key+'-launcher.stderr')).open('xb') as err:
        child=subprocess.Popen([str(ROOT/'.venv/Scripts/python.exe'),'-X','utf8','-u','-B',str(ROOT/'scripts/pf1_job.py'),key],cwd=ROOT,stdout=out,stderr=err);owner.assign(child.pid)
        try:
            while child.poll() is None:
                if time.time()>outer:raise TimeoutError('Finite PF1 controller window ended')
                time.sleep(10)
        finally:owner.close()
    if child.returncode:raise RuntimeError('PF1 registered job failed; preserve its latest complete state: '+key)
    s,h=state();role=h['jobs'][key]['role'];rid=h['last_'+role+'_run_id'];run=ROOT/'runs'/rid;metrics=read_json(run/'metrics.json')
    print(json.dumps({'at':utcnow(),'job':key,'run_id':rid,'complete':metrics['complete'],'effective_unique':metrics.get('effective_unique'),'BO3':metrics.get('series_returned')}),flush=True)
    return rid,metrics

def train(arm,outer):
    s,h=state();record=h['arms'].get(arm,{})
    if record.get('complete'):return
    previous=record.get('last_run_id');count=record.get('raw_count',0)
    # Failed setup cases keep their labels and costs even when the latest
    # usable scientific state is still an earlier raw.
    for rid in h['training_run_ids']:
        config=read_json(ROOT/'runs'/rid/'config.json');key=config.get('key','')
        if key.startswith('train_'+arm+'_'):count=max(count,int(key.rsplit('_',1)[1]))
    while True:
        s,h=state();record=h['arms'].get(arm,{});effective=record.get('effective_unique',0)
        # Actual accepted native/head timing; add observed science cost per
        # credited unique after the first raw, never a template throughput.
        rate=h['measured_initial_GPU_seconds_per_decision']
        if record.get('forecast_valid_unique',0)>0:rate=max(rate,record['forecast_valid_GPU_seconds']/record['forecast_valid_unique'])
        remaining=163840-effective;other=163840-h['arms'].get('S4' if arm=='S3' else 'S3',{}).get('effective_unique',0)
        estimate=(remaining+other)*rate+1800
        amend_needed('GPU',estimate,max(1,math.ceil(estimate/25000)))
        s,h=state();count+=1;key=f'train_{arm}_{count:03}';output=(BASE/('train-'+arm)).relative_to(ROOT).as_posix();cfg={'arm':arm,'role':'training','ticket_seconds':28800,'return_reserve_seconds':900,'output_folder':output,'expected_growth_bytes':16*2**30,'target_effective_unique':163840}
        if h.get('matched_startup_amendment'):cfg.update(matched_startup_amendment=h['matched_startup_amendment'],execution_repair=h['execution_repair'])
        if previous:
            latest=read_json(ROOT/'runs'/previous/'prediction-recovery/latest.json');cfg.update(resume=latest['full_state'],previous_run=previous)
        h['jobs'][key]=cfg;h['status']='scientific_training';s['current_phase']='PF1_'+arm+'_TRAINING';s['next_action']='Complete fixed S3/S4 training then original frozen4920BO3 comparison';save(s)
        rid,m=run_job(key,outer);s,h=state();charge=read_json(ROOT/'runs'/rid/'attempts.json')[0]['counted_execution_seconds'];latest=read_json(ROOT/'runs'/rid/'prediction-recovery/latest.json');assert latest['checkpoint_bundle']==m['checkpoint_bundle'] and m['D_all_tensors_unchanged'] and m['predictor_all_tensors_unchanged']
        point=ROOT/latest['full_state']['path'];import torch
        full=torch.load(point,map_location='cpu',weights_only=False);st=full['state'];identities=[v for u in st['updates'] for v in u['first_epoch_successful_unique_identities']];assert len(identities)==len(set(identities))==m['effective_unique']
        h['arms'][arm]={'last_run_id':rid,'raw_count':count,'complete':m['complete'],'effective_unique':m['effective_unique'],'optimizer_steps':m['optimizer_steps'],'version':m['version'],'BO3_cursor':m['BO3_cursor'],'counted_GPU_seconds':record.get('counted_GPU_seconds',0)+charge,'forecast_valid_GPU_seconds':record.get('forecast_valid_GPU_seconds',0)+charge,'forecast_valid_unique':record.get('forecast_valid_unique',0)+m['effective_unique']-effective,'latest_complete_state':latest['full_state'],'metrics':ref(ROOT/'runs'/rid/'metrics.json'),'unique_first_epoch_identities_audited':len(identities)}
        if m['complete']:
            assert m['effective_unique']>=163840 and m['partial_PPO'] is None;h['arms'][arm]['endpoint']=ref(ROOT/output/'model.pt');h['arms'][arm]['natural_overshoot']=m['effective_unique']-163840
        save(s);previous=rid
        if m['complete']:return

def freeze_evaluation():
    s,h=state();path=BASE/'EVAL_SCHEDULE_FROZEN.json'
    if h.get('evaluation_schedule'):assert h['evaluation_schedule']==ref(path);return ref(path)
    tasks=read_json(BASE/'EVAL_TASKS_FROZEN.json');protocol=read_json(ROOT/h['protocol']['path']);policies={'D':tasks['D_original_policy']}
    for arm in ('S3','S4'):
        endpoint=h['arms'][arm]['endpoint'];policies[arm]={'id':arm,'kind':'pf1_prediction_action','path':protocol['D_bundle'],'arm':arm,'protocol':h['protocol'],'feature_schema':h['feature_schema'],'head':endpoint}
    frozen={**tasks,'policies':policies,'fixed_endpoints':{arm:h['arms'][arm]['endpoint'] for arm in ('S3','S4')},'tasks_frozen_before_training':ref(BASE/'EVAL_TASKS_FROZEN.json')}
    if path.exists():assert read_json(path)==frozen
    else:atomic_json(path,frozen)
    source=protocol['evaluation']['D_original410_exact_input_reuse_only'];source_dir=(ROOT/source['series']['path']).parent;output=BASE/'eval-D';output.mkdir(exist_ok=True)
    assert sha256(ROOT/source['series']['path'])==source['series']['sha256']
    for f in source_dir.rglob('*'):
        if not f.is_file() or f.name in ('metrics.json',) or f.suffix=='.zip':continue
        target=output/f.relative_to(source_dir);target.parent.mkdir(parents=True,exist_ok=True)
        if target.exists():assert sha256(target)==sha256(f);continue
        if f.name=='series.jsonl':shutil.copyfile(f,target)
        else:os.link(f,target)
    from scripts.pf1_evaluation_worker import recover
    rows=recover(output,read_json(path),'D');assert len(rows)==410
    atomic_json(BASE/'D410_EXACT_REUSE_ACCEPTED.json',{'at':utcnow(),'source':source,'rows':410,'task_policy_opponent_seed_seat_exact':True,'original_game_fields_unchanged':True,'new_BO3':0})
    h['evaluation_schedule']=ref(path);h['evaluation_progress']={'D':{'series_returned':410,'complete':False},'S3':{'series_returned':0,'complete':False},'S4':{'series_returned':0,'complete':False}};save(s);return ref(path)

def evaluate_all(outer):
    binding=freeze_evaluation()
    for arm in ('D','S3','S4'):
        while True:
            s,h=state();record=h['evaluation_progress'][arm]
            if record['complete']:break
            # Reuse real no-search D and new cached-readout native timings.
            rate=12. if arm=='D' else h['measured_initial_eval_seconds_per_BO3']
            if record.get('series_returned',0)>410 and record.get('CPU_seconds',0):rate=max(rate,record['CPU_seconds']/record['series_returned'])
            remaining=sum(1640-v['series_returned'] for v in h['evaluation_progress'].values());amend_needed('CPU',remaining*max(rate,25)+1800,max(1,math.ceil(remaining*max(rate,25)/17000)))
            s,h=state();count=record.get('raw_count',0)+1
            # A setup failure can reserve a label without advancing the journal.
            while (BASE/f'eval_{arm}_{count:03}-launcher.stdout').exists() or (BASE/f'eval_{arm}_{count:03}-launcher.stderr').exists():
                count+=1
            key=f'eval_{arm}_{count:03}';cfg={'arm':arm,'role':'evaluation','ticket_seconds':21600,'return_reserve_seconds':4200,'output_folder':(BASE/('eval-'+arm)).relative_to(ROOT).as_posix(),'expected_growth_bytes':4*2**30,'schedule':binding}
            if record.get('last_run_id'):cfg['previous_run']=record['last_run_id']
            elif arm=='D':
                original=read_json(ROOT/h['protocol']['path'])['evaluation']['D_original410_exact_input_reuse_only']
                cfg['previous_run']=original['run_id']
                cfg['previous_output_folder']=Path(original['series']['path']).parent.as_posix()
            h['jobs'][key]=cfg;h['status']='frozen_endpoint_evaluation';s['current_phase']='PF1_'+arm+'_EVALUATION';save(s);rid,m=run_job(key,outer)
            s,h=state();h['evaluation_progress'][arm]={'last_run_id':rid,'raw_count':count,'series_returned':m['series_returned'],'complete':m['complete'],'CPU_seconds':record.get('CPU_seconds',0)+read_json(ROOT/'runs'/rid/'attempts.json')[0]['counted_execution_seconds'],'metrics':ref(ROOT/'runs'/rid/'metrics.json')};save(s)
            if m['summary']['errors']:raise RuntimeError('Actual endpoint evaluation contains an error; preserve it and diagnose before continuing')

def main():
    s,h=state()
    if s['active_run_id'] in h['evaluation_run_ids']:
        # A stopped local process does not cancel the original server ticket.
        # The attachment path checks both the OS lock and the service identity
        # before reading or returning any artifact.
        sys.path.insert(0,str(ROOT/'scripts'))
        from scripts.pf1_eval_reattach import main as attach
        return attach()
    outer=time.time()+72*3600;assert h['scientific_training_admitted'] and not s['active_run_id'] and not h['finite_executor']
    identity={'pid':os.getpid(),'created':psutil.Process().create_time(),'deadline_unix':outer,'kind':'PF1_single_local_finite_sequence','no_offline_delegation':True};h['finite_executor']=identity;save(s);print(json.dumps(identity),flush=True)
    try:
        for arm in ('S3','S4'):train(arm,outer)
        evaluate_all(outer)
        from scripts.pf1_report import main as report
        report()
    finally:
        s,h=state();assert h['finite_executor']==identity;h['finite_executor']=None;save(s)
if __name__=='__main__':main()
