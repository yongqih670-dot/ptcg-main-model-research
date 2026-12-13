"""Sole DM6 control namespace. Historical code and states remain immutable."""
import sys,os,time,json,copy,hashlib,shutil,subprocess
from pathlib import Path
M=Path(__file__).resolve().parent
S5=M.parent/'DM5-specialist-league-controlled-ppo-20261212'
sys.path.insert(0,str(S5))
from dm5_base import ROOT,A,OWNER,exclusive,verify,load,save,utcnow,ref,digest,deck,deck_hash,D1,CORPUS,DM1,idle,GIB,validate_no_unreconciled_remote,check,put,D,E,R,P,RUN,REMOTE,REL,DM4,SHARED,MODEL,LOCK,SP,LP,PP,ssh,filemap
STAGE=M.name
DSID=59733136
ANCHOR='cc12eb068ce025caa67ceabf4b48118d68bb791c83b8cce21187e5fb9feb622d'
F0='6237e143a5c3';L0='deffb774eab7'
OL=M/'online'
def phase(s):return s['forward_phases']['DM6']
def publish(s,action):
    h=phase(s)
    s.update(current_phase='DM6_'+h['status'].upper(),next_action=action,updated_at=utcnow())
    l=load(LP)
    l.update(at=s['updated_at'],current_phase=s['current_phase'],next_action=action,active_run_id=s['active_run_id'],budget_snapshot=s['budget_used'],DM6=h,controller_thread_id=OWNER,observed_active_stage=h['status'])
    save(LP,l); save(SP,s)
def budgetcheck(s,gpu=0,cpu=0,raw=0,local=0):
    b=s['budget_used'];p=load(PP)['budget'];h=phase(s);base=h['baseline_budget_used']
    for key,maxval,delta,reserve in [('gpu_job_wall_hours',h['GPU_hours_max'],gpu,8),('cpu_job_wall_hours',h['CPU_hours_max'],cpu,12),('executed_research_experiments',h['total_raw_max'],raw,6)]:
        check(b[key]+delta<=min(base[key]+maxval,p[key+'_max']-reserve),'Insufficient '+key)
    check(shutil.disk_usage(ROOT).free>=(20+local)*GIB and b['new_workspace_artifacts_gib']+local<=p['new_workspace_artifacts_gib_max'],'Insufficient local space')
def activate():
    s=idle();l=load(LP);p=load(PP);b=p['budget'];old=s['forward_phases']['DM5']
    check(s['current_phase']==l['current_phase']=='DM5_ARCHIVED' and old==l['DM5'] and l['budget_snapshot']==s['budget_used'] and 'DM6' not in s['forward_phases'],'previous')
    validate_no_unreconciled_remote(ROOT,s)
    check(s['goal_status']=='paused' and l['NT1_still_paused'] and l['PB2_D_TIGHT_KO_FORMAL']['stop_archive_status']=='sealed','paused')
    check(s['active_server_location']['root']==p['execution']['hybrid']['active_project_root']==REMOTE,'server')
    check([b['gpu_job_wall_hours_reserved_final'],b['cpu_job_wall_hours_reserved_final'],p['stopping']['new_raw_research_runs_reserved_final'],b['disk_free_gib_min']]==[8,12,6,20],'reserves')
    original=load(M/'SOURCE_USER_REQUEST.json');request=(M/'RECEIVED_INSTRUCTION.txt').read_text('utf8')
    check(original['delivery']['threadId']==OWNER and original['original']['type']=='userMessage' and original['original']['content'][0]['text'].strip() in request and STAGE in request and len(request)>8000,'instruction')
    rec=load(REL/'KAGGLE_SUBMISSION_RECEIPT.json');parity=load(REL/'PACKAGE_PARITY.json');man=load(REL/'package-manifest.json')
    check(rec['submission_id']==DSID and rec['archive']==parity['archive']==ref(REL/'submission.tar.gz') and rec['archive']['sha256']==ANCHOR and parity['exact'] and parity['actions_checked']==7455 and man['model_sha256']==MODEL and man['exact_deck_sha256']==D1 and not man['energy_rule_enabled'],'binding')
    closure=load(verify(old['closure']));check(closure['complete'] and closure['promotion_status']=='NOT_PROMOTED' and closure['local_job_lock_absent'] and load(verify(old['server_idle']))['all_cgroups_empty'],'old closure')
    originals=load(verify(old['activation']))['protected_original_files']
    for link in originals.values():verify(link)
    for link in closure['manifest'].values():verify(link)
    for f in (DM4.parent/'dm5-specialist-pool-v1',DM4.parent/'dm5-A-original-ppo-endpoint',DM4.parent/'dm5-B-specialist-ppo-endpoint',ROOT/'releases/validation/dm5-specialist-league-ppo-20261212'):
        for n in filemap(f):
            obj=ref(f/n);originals[obj['path']]=obj
    for obj in [old['closure'],old['report'],*closure['manifest'].values()]:originals[obj['path']]=obj
    inputs=[ref(x) for x in [ROOT/'AGENTS.md',ROOT/'research/AUTONOMOUS_RESEARCH.md',A/'CURRENT_GOAL.md',D/'STAGE_REPORT.md',D/'STAGE_CLOSURE.json',S5/'STAGE_REPORT.md',S5/'STAGE_CLOSURE.json',REL/'KAGGLE_SUBMISSION_RECEIPT.json',REL/'PACKAGE_PARITY.json',REL/'package-manifest.json',S5/'dm5_control.py']]
    backup=M/'before_activation';backup.mkdir(exist_ok=False)
    for f in [SP,LP,PP]:
        shutil.copyfile(f,backup/f.name);check(digest(f)==digest(backup/f.name),'concurrent change')
    raw=dict(engineering=20,training=10,evaluation=14)
    auth=put(A/'authorizations'/(STAGE+'.json'),dict(at=utcnow(),stage=STAGE,owner=OWNER,source=ref(M/'SOURCE_USER_REQUEST.json'),received=ref(M/'RECEIVED_INSTRUCTION.txt'),goal=dict(createdAt=1797160980,token_budget=None),single_gpu=[6,7,4,5],CPU_max=4,GiB=48,trigger=740,max_gap=800,net_train_s=28800,protected=[8,12,6,20],train_only_after_online_and_audit=True,Kaggle_uploads_allowed=0,search_deployment=False))
    cap=put(M/'BUDGET_INITIAL.json',dict(at=utcnow(),authority=auth,used=s['budget_used'],policy_before=ref(backup/'policy.json'),before=b,after=b,stage=dict(GPUh=18.34,CPUh=32,raw=raw),server_cap_GiB=618,
         basis='No project cap change. DM5 PPO 10.684 GPUh total; two engineering runs and margin inside ordinary balance. DM5 9.306 GiB included three BC corpora. Monitor before each job, compress raw online logs losslessly.'))
    activation=put(M/'ACTIVATION.json',dict(at=utcnow(),controller_chat=OWNER,authority=auth,previous=old['closure'],inputs=inputs,protected_original_files=originals,backups=[ref(f) for f in backup.iterdir()],online_receipt=ref(REL/'KAGGLE_SUBMISSION_RECEIPT.json'),budget=cap,old_tasks_sealed=True))
    s['forward_phases']['DM6']=dict(status='online_snapshot',activation=activation,authority=auth,baseline_budget_used=s['budget_used'].copy(),budget_amendments=[cap],raw_limits=raw,total_raw_max=sum(raw.values()),CPU_hours_max=32,GPU_hours_max=18.34,training_run_ids=[],engineering_run_ids=[],evaluation_run_ids=[],scientific_training_admitted=False,upload_allowed=False,uploads=0,online_baseline=[59733136,59696926],last_server_cap=618*GIB)
    s['controller_handoff_receipt']=activation
    p['forward_authorizations']['DM6']=auth;p['updated_at']=utcnow()
    budgetcheck(s,gpu=18.34,cpu=32,raw=44,local=1)
    save(PP,p);publish(s,'DM6 first phase only. Obtain official public DM4 episodes, audit public decisions and deterministic tactics. No training admitted.')
    print(activation,len(originals))
if __name__=='__main__':
    with exclusive(LOCK):activate()
