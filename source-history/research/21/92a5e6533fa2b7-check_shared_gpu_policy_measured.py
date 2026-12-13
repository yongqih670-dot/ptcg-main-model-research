"""CPU-only adversarial checks of the inactive concrete shared proposal."""
import copy,datetime,hashlib,json,pathlib,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from shared_gpu_policy import *
def main():
    began=time.monotonic();checks=[]
    def check(name,call,error=None):
        try:call()
        except Exception as e:
            if error is None or not isinstance(e,error):raise
        else:
            if error is not None:raise AssertionError(name+' was accepted')
        checks.append({'name':name,'status':'PASS'})
    digest='a'*64
    auth={'schema':1,'status':'DIRECT_USER_CONFIRMED','scope':'v6-GPU5-controlled-shared-B4','source_kind':'primary_user_reply','proposal_sha256':digest,'new_B_cases':4,'whole_case_seconds':8100,'new_GPU_seconds_max':32400,'new_scientific_training':False,'all_old_results_originals_and_fees_retained':True,'direct_user_reply':'DISPOSABLE TEST ONLY; never persisted as authorization'}
    check('Pure exact confirmation schema accepts a disposable fixture',lambda:validate_authorization(auth,digest))
    for name,changes in [('Delegated recommendation',{'source_kind':'delegated_suggestion'}),('Unapproved proposal',{'status':'PROPOSAL_ONLY'}),('Other proposal hash',{'proposal_sha256':'b'*64}),('Missing actual reply',{'direct_user_reply':''}),('Fifth case',{'new_B_cases':5}),('Changed135minute ceiling',{'whole_case_seconds':8101}),('More9GPUhours',{'new_GPU_seconds_max':32401}),('Science enabled',{'new_scientific_training':True})]:
        check('Reject '+name,lambda c=changes:validate_authorization({**auth,**c},digest),PermissionError)
    check('Actual absent shared authority blocks admission',lambda:require_authorization(ROOT),PermissionError)
    row=parse_pmon('5 3218655 C 3 2 - - - - 1980 0 python')
    check('Actual supported pmon columns interpret1980MiB',lambda: (_ for _ in ()).throw(AssertionError()) if row!={'pid':3218655,'SM':3,'memory':2,'framebuffer_MiB':1980} else None)
    check('Unsupported pmon metric never becomes zero',lambda:parse_pmon('5 3218655 C - 2 - - - - 1980 0 python'),ValueError)
    check('Wrong physical GPU rejected',lambda:parse_pmon('6 3218655 C 3 2 - - - - 1980 0 python'),ValueError)
    allowed={'11':{'uid':1005,'start_ticks':123}};ident={'11':{'uid':1005,'start_ticks':123,'cgroup':'0::/other.service'},'22':{'uid':1005,'start_ticks':456,'cgroup':'0::/app.slice/owned.service'}}
    rows=[{'pid':11,'framebuffer_MiB':1980},{'pid':22,'framebuffer_MiB':10000}]
    check('Observed external birth and exact owned cgroup coexist within caps',lambda:validate_processes(rows,ident,allowed,'owned.service',30000))
    check('PID reuse rejected',lambda:validate_processes(rows,{**ident,'11':{**ident['11'],'start_ticks':124}},allowed,'owned.service',30000),RuntimeError)
    check('Unknown process rejected',lambda:validate_processes(rows,ident,{},'owned.service',30000),RuntimeError)
    check('Owned-unit substring cannot impersonate cgroup',lambda:validate_processes(rows,{**ident,'22':{**ident['22'],'cgroup':'0::/fake-owned.service-suffix'}},allowed,'owned.service',30000),RuntimeError)
    check('Own10GiB cap retained',lambda:validate_processes([rows[0],{'pid':22,'framebuffer_MiB':10241}],ident,allowed,'owned.service',30000),MemoryError)
    check('External3GiB cap enforced',lambda:validate_processes([{'pid':11,'framebuffer_MiB':3073},rows[1]],ident,allowed,'owned.service',30000),MemoryError)
    check('Physical GPU20GiB free reserve enforced',lambda:validate_processes(rows,ident,allowed,'owned.service',20479),MemoryError)
    check('Vanished frozen external process invalidates comparability',lambda:validate_processes([rows[1]],ident,allowed,'owned.service',30000),RuntimeError)
    check('Stale observation fails closed',lambda:validate_foreign_sample({'supported':True,'SM':2,'observed_unix':0},6),RuntimeError)
    check('Future observation fails closed',lambda:validate_foreign_sample({'supported':True,'SM':2,'observed_unix':2},1),RuntimeError)
    check('One>50pct external spike stops owned work',lambda:validate_foreign_sample({'supported':True,'SM':51,'observed_unix':1},1),RuntimeError)
    check('Three consecutive>25pct samples stop owned work',lambda:validate_foreign_sample({'supported':True,'SM':26,'observed_unix':1},1,2),RuntimeError)
    sample={'GPU':GPU,'limits':LIMITS,'external_identity':allowed,'complete':True,'coverage':1.,'maximum_gap_seconds':1.1,'violations':[],'foreign_SM':{'median':2,'p95':4},'foreign_memory':{'p95':2},'foreign_framebuffer_MiB_max':1980}
    good=[copy.deepcopy(sample) for _ in range(4)]
    check('All four balanced complete traces required',lambda:performance_gate(good))
    uneven=copy.deepcopy(good);uneven[2]['foreign_SM']['p95']=8
    check('Cross-case interference imbalance rejects entire round',lambda:performance_gate(uneven),ValueError)
    missing=copy.deepcopy(good);missing[0]['coverage']=.98
    check('Incomplete trace rejects entire round',lambda:performance_gate(missing),ValueError)
    check('Three cases never substitute for four',lambda:performance_gate(good[:3]),ValueError)
    before=set((ROOT/'reports').glob('job-*'))
    for name,command in [('real-GPU-launcher',[str(ROOT/'run_job.py'),'checkpoint_watchdog.py','B','baseline','--kind','GPU','--seconds','7860','--cores','4','--interactive-archive','--benchmark-case','0']),('real-protocol-freeze',[str(ROOT/'performance.py'),'freeze'])]:
        actual=subprocess.run([sys.executable,'-B',*command],capture_output=True,text=True,timeout=15)
        (ROOT/'reports'/(name+'-authorization-block.stderr')).write_text(actual.stderr,encoding='utf-8')
        check('Actual '+name+' blocked before registration',lambda a=actual: (_ for _ in ()).throw(AssertionError(a.stderr)) if a.returncode==0 or 'Shared GPU admission has not been approved' not in a.stderr else None)
    assert set((ROOT/'reports').glob('job-*'))==before and not list((ROOT/'reports').glob('benchmark-registration-*.json')) and not (ROOT/'PERFORMANCE_PROTOCOL.json').exists()
    observed_path=sorted((ROOT/'reports').glob('GPU5_EXTERNAL_LOAD-*.json'))[-1]
    observed=json.loads(observed_path.read_text(encoding='utf-8'))
    check('Actual full300sample GPU5 load passes proposed envelope',lambda:validate_preflight(observed))
    excessive=copy.deepcopy(observed);excessive['sm_percent']['p95']=21
    check('Preflight over20pct p95 rejected',lambda:validate_preflight(excessive),ValueError)
    excessive=copy.deepcopy(observed);excessive['framebuffer_MiB']['maximum']=3073
    check('Preflight over3GiB rejected',lambda:validate_preflight(excessive),ValueError)
    excessive=copy.deepcopy(observed);excessive['samples']=299
    check('Short preflight rejected',lambda:validate_preflight(excessive),ValueError)
    proposal=json.loads((ROOT/'GPU_SHARED_PROPOSAL.json').read_text(encoding='utf-8'))
    assert proposal['limits']==LIMITS and proposal['GPU']==GPU and proposal['status']=='PROPOSAL_ONLY_NOT_AUTHORIZED'
    record={'status':'PASS','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'checks':checks,'actual_GPU_tickets_or_jobs':0,'shared_policy_authorized':False,'proposal_sha256':hashlib.sha256((ROOT/'GPU_SHARED_PROPOSAL.json').read_bytes()).hexdigest(),'policy_source_sha256':hashlib.sha256((ROOT/'shared_gpu_policy.py').read_bytes()).hexdigest(),'actual_wall_seconds':time.monotonic()-began}
    with (ROOT/'reports/SHARED_GPU_POLICY_MEASURED_CPU_CHECKS.json').open('x',encoding='utf-8') as f:json.dump(record,f,indent=2)
    with (ROOT/'reports/preparation-shared-policy-measured-CPU-checks.json').open('x',encoding='utf-8') as f:json.dump({'aggregation_id':'framework-v6-shared-policy-measured-CPU-checks','kind':'CPU','charged_seconds':time.monotonic()-began,'method':'Actual CPU policy negative tests and real launcher/freeze authorization-block checks; no GPU task.','science_credit':0},f,indent=2)
    print(json.dumps({'status':'PASS','checks':len(checks),'actual_GPU_jobs':0,'shared_execution_authorized':False}),flush=True)
if __name__=='__main__':main()
