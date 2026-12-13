"""Single-controller DM5 state and immutable inputs."""
from pathlib import Path
import sys,os,time,shutil,hashlib,json,copy,subprocess
M=Path(__file__).resolve().parent
D=M.parent/'DM4-fast-cuda-top100-bc-ppo-20261211'
E=M.parent/'DM3-top100-bc-and-league-ppo-20261210'
sys.path[:0]=[str(M.parents[3]),str(E),str(D)]
from dm3_common import ROOT,AUTONOMY as A,OWNER,exclusive,verify,load,save,utcnow,ref,digest,deck,deck_hash,D1,CORPUS,DM1,idle,GIB
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from scripts.ptcg_ssh_transfer import approved_ssh_command
RUN='20261211T232152Z_dm4-ppo-05_9e260d'
P=ROOT/'runs'/RUN
R=P/'remote-results'
REMOTE='/srv/storage4/project_user/ptcg-hybrid-v3'
DM4=ROOT/'agents/learned/dm4-D1-ppo-endpoint'
SHARED='c1f4ec651638a03f8227d58f2fef8aaa02f2736bd7fad7a591cf73ceb1f27488'
MODEL='4e50196af2a6660465625b8a2e4f7d3c7f80cf587c6d155250602e25d98cadcb'
CHECK='950b7719b02a10cb67ed7efcd4d3075e6cb09abd9c6a24cb0e5e59ced144d7fc'
REL=ROOT/'releases/validation/dm4-fast-top100-ppo-20261211'
NEW=ROOT/'releases/validation/dm5-specialist-league-ppo-20261212'
GROUPS={'6237e143a5c3':'DM5_BC_BLAZIKEN_DRAGAPULT','deffb774eab7':'DM5_BC_LOPUNNY_FROSLASS','27d93fec501f':'DM5_BC_CLEFAIRY_TERABOX'}
ARMS=['DM4_D1','DM5_A_ORIGINAL','DM5_B_SPECIALIST']
LOCK=A/'hs4-controller.lock'
SP=A/'state.json'; LP=A/'latest-continuation.json'; PP=A/'policy.json'
def phase(s):return s['forward_phases']['DM5']
def check(ok,msg):
    if not ok:raise ValueError(msg)
def put(path,data):
    check(not path.exists(),str(path)+' already exists')
    save(path,data)
    return ref(path)
def publish(s,action):
    h=phase(s)
    s.update(current_phase='DM5_'+h['status'].upper(),next_action=action,updated_at=utcnow())
    l=load(LP)
    l.update(at=s['updated_at'],current_phase=s['current_phase'],next_action=action,
             active_run_id=s['active_run_id'],budget_snapshot=s['budget_used'],DM5=h,controller_thread_id=OWNER,
             observed_active_stage=h['status'])
    save(LP,l); save(SP,s)
def ssh(request,timeout=300):
    config=load(ROOT/'runs/20261211T023248Z_dm3-ppo-science-07_dd78f6/config.json')
    done=subprocess.run(approved_ssh_command(config),input=request.encode(),capture_output=True,timeout=timeout)
    if done.returncode:raise RuntimeError(done.stderr.decode(errors='replace')[-2500:])
    return json.loads(done.stdout)
def filemap(path):
    return {x.relative_to(path).as_posix():digest(x) for x in sorted(path.rglob('*')) if x.is_file() and '__pycache__' not in x.parts}
def budgetcheck(s,gpu=0,cpu=0,raw=0,local=0):
    b=s['budget_used'];p=load(PP)['budget'];h=phase(s);base=h['baseline_budget_used']
    for key,maxval,delta,reserve in [('gpu_job_wall_hours',h['GPU_hours_max'],gpu,8),('cpu_job_wall_hours',h['CPU_hours_max'],cpu,12),('executed_research_experiments',h['total_raw_max'],raw,6)]:
        check(b[key]+delta<=min(base[key]+maxval,p[key+'_max']-reserve),'Insufficient '+key)
    check(shutil.disk_usage(ROOT).free>=(20+local)*GIB and b['new_workspace_artifacts_gib']+local<=p['new_workspace_artifacts_gib_max'],'Insufficient local space')
def register():
    s=idle();l=load(LP);p=load(PP);b=p['budget']
    check(s['current_phase']==l['current_phase']=='DM4_ARCHIVED' and s['forward_phases']['DM4']==l['DM4'] and s['budget_used']==l['budget_snapshot'] and 'DM5' not in s['forward_phases'],'unexpected controller state')
    validate_no_unreconciled_remote(ROOT,s)
    check(s['goal_status']=='paused' and l['NT1_still_paused'] and l['PB2_D_TIGHT_KO_FORMAL']['stop_archive_status']=='sealed','pause boundary')
    check(s['active_server_location']['root']==p['execution']['hybrid']['active_project_root']==REMOTE,'root')
    check([b['gpu_job_wall_hours_reserved_final'],b['cpu_job_wall_hours_reserved_final'],p['stopping']['new_raw_research_runs_reserved_final'],b['disk_free_gib_min']]==[8,12,6,20],'reserves')
    check(digest(M/'DIRECT_USER_INSTRUCTION.txt')=='ac35e162614e779d971238f47307687e26471c7e1c85ffc85587aa21c046cd36','instruction')
    h=l['DM4'];cl=load(verify(h['closure']));pr=load(verify(h['protocol'])); result=load(verify(cl['PPO']))
    check(cl['complete'] and cl['local_job_lock_absent'] and cl['report']==ref(D/'STAGE_REPORT.md') and s['last_run_id']==RUN,'closure')
    check(digest(DM4/'model.pt')==MODEL==result['endpoint']['sha256'] and deck_hash(deck(DM4/'deck.csv'))==D1,'export')
    cp=result['latest_recovery_point']
    check([cp[k] for k in ['version','generation','cursor','complete_BO3','unique','path','sha256']]==[110,20,3670,3003,766713,'dm4-objects/checkpoint-00020.pt',CHECK] and result['pending_objects']==[] and result['complete'],'science state')
    idx=load(R/'DM4_OBJECT_INDEX.json');ar=load(R/'DM4_RETAINED_ARCHIVE.json')
    term=load(P/'remote-terminal.json')
    check(term['empty_cgroup'] and term['identity']==ar['identity'] and ar['file_and_full_SHA256_verified'] and ar['original_objects_retained'] and ar['objects']==idx['objects'] and idx['recovery_points'][-1]==cp and len(idx['recovery_points'])==2 and idx['recovery_points']==load(P/'DM4_SCIENCE_ACCOUNTING.json')['two_recovery_points'],'retained evidence')
    sub=load(REL/'KAGGLE_SUBMISSION_RECEIPT.json')
    check(sub['submission_id']==59733136 and sub['active_submission_ids']==[59733136,59696926] and sub['kaggle_status']=='COMPLETE','online identity')
    inputs=[ROOT/'AGENTS.md',ROOT/'research/AUTONOMOUS_RESEARCH.md',A/'CURRENT_GOAL.md',D/'FROZEN_EVALUATION_SCHEDULE.json',R/'DM4_OBJECT_INDEX.json',R/'DM4_RETAINED_ARCHIVE.json',P/'remote-terminal.json',P/'DM4_SCIENCE_ACCOUNTING.json',REL/'KAGGLE_SUBMISSION_RECEIPT.json',DM4/'spec.json',DM4/'model.pt',DM4/'deck.csv',E/'STAGE_REPORT.md']
    for v in [h['closure'],h['protocol'],cl['report'],cl['PPO'],cl['panels']['A'],cl['panels']['B'],h['cohort'],l['DM3']['opponent_policy_bindings'],pr['original_split'],l['DM3']['cohort'],sub['archive'],sub['snapshot_after'],h['activation'],cl['owned_server_idle'],cl['local_idle_evidence']]:
        inputs.append(verify(v))
    for nm in ['A','B']:
        panel=load(D/('PANEL_'+nm+'.json'));check(panel['zero_protocol_failures'] and panel['BO3']=={'A':1920,'B':1440}[nm],'DM4 panel')
    originals=load(verify(h['activation']))['protected_original_files']
    for v in originals.values():verify(v)
    for folder in [DM4,DM4.parent/'dm4-BC-endpoint',REL,DM4.parent/'dm3-opponent-pool-v2']:
        for name,raw in filemap(folder).items():
            entry=ref(folder/name); originals[entry['path']]=entry
    for x in list((ROOT/'ptcg_lab').glob('dm4*.py'))+inputs:
        item=ref(x);originals[item['path']]=item
    backups=M/'before_activation';backups.mkdir(exist_ok=True)
    for f in [SP,LP,PP]:
        shutil.copyfile(f,backups/f.name);check(digest(f)==digest(backups/f.name),'concurrent modification')
    quota=dict(engineering=8,training=14,evaluation=16)
    auth=put(A/'authorizations'/(M.name+'.json'),dict(at=utcnow(),stage=M.name,owner=OWNER,instruction=ref(M/'DIRECT_USER_INSTRUCTION.txt'),parent_run=RUN,
       allowed_GPU_order=[6,7,4,5],max_GPU=1,CPU=4,GiB=48,trigger_s=740,hard_gap_s=800,net_train_limit_s=28800,initial_GPUh_CPUh=[32,24],raw_limits=quota,
       forward_actual_need=True,protected=[8,12,6,20],Kaggle_uploads_allowed=0))
    before=b.copy()
    b['gpu_job_wall_hours_max']=max(b['gpu_job_wall_hours_max'],int(s['budget_used']['gpu_job_wall_hours']+32+8+0.999999))
    b['new_workspace_artifacts_gib_max']=max(b['new_workspace_artifacts_gib_max'],int(s['budget_used']['new_workspace_artifacts_gib']+20+0.999999))
    amendment=put(M/'BUDGET_INITIAL.json',dict(at=utcnow(),authority=auth,before=before,after=b,used=s['budget_used'],basis='32h DM5 initial authorized ceiling. 2 x DM4 PPO plus BC and engineering. DM4 4.38 GiB added, 10800 vs 4160 BO3 and three BC sets, 20 GiB headroom.',previous=ref(backups/'policy.json')))
    activation=put(M/'ACTIVATION.json',dict(at=utcnow(),controller_chat=OWNER,authority=auth,previous=h['closure'],protected_original_files=originals,
       backups=[ref(x) for x in backups.iterdir()],online_receipt=ref(REL/'KAGGLE_SUBMISSION_RECEIPT.json'),budget=amendment,old_tasks_sealed=True,old_spec_version_ignored=load(DM4/'spec.json')['checkpoint_version']))
    s['forward_phases']['DM5']=dict(status='binding_parent',activation=activation,authority=auth,baseline_budget_used=s['budget_used'].copy(),budget_amendments=[amendment],
        raw_limits=quota,total_raw_max=38,CPU_hours_max=24,GPU_hours_max=32,training_run_ids=[],engineering_run_ids=[],evaluation_run_ids=[],scientific_training_admitted=False,
        upload_allowed=False,uploads=0,online_baseline=[59733136,59696926])
    s['controller_handoff_receipt']=activation
    p['forward_authorizations']['DM5']=auth;p['updated_at']=utcnow()
    save(PP,p);publish(s,'Verify the original retained v110 state and freeze DM5 before any scientific updates.')
    print(activation,b['gpu_job_wall_hours_max'],b['new_workspace_artifacts_gib_max'],len(originals))
if __name__=='__main__':
    with exclusive(LOCK):register()
