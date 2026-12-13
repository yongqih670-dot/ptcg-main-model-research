"""CPU-only adversarial fallback/coverage/source authority checks."""
import copy,datetime,hashlib,json,pathlib,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from nvml_fallback import recover_row,audit_recovery,Unobserved
from shared_gpu_policy import parse_pmon,trace_metrics,validate_foreign_sample,require_authorization,validate_authorization
def main():
    began=time.monotonic();checks=[]
    def check(name,fn,error=None):
        try:fn()
        except Exception as e:
            if error is None or not isinstance(e,error):raise
        else:
            if error:raise AssertionError(name+' unexpectedly accepted')
        checks.append({'name':name,'status':'PASS'})
    class Good:
        def fresh(self,pid,start,end):return {'samples':[{'pid':pid,'timestamp_us':int((start+.3)*1e6),'SM':17,'memory':7},{'pid':pid,'timestamp_us':int((start+.6)*1e6),'SM':2,'memory':1}],'events':[{'read_returncode':0}]}
        def framebuffer(self,pid):return 1980
    raw='5 3218655 C - 2 - - - - 1980 0 python'
    a=recover_row(raw,10,11,Good());assert a['SM']==17 and a['memory']==2 and a['framebuffer_MiB']==1980
    check('Missing SM uses maximum fresh same-window numeric NVML value',lambda:audit_recovery(a))
    b=recover_row('5 3218655 C 3 - - - - - 1980 0 python',10,11,Good());assert b['SM']==3 and b['memory']==7
    check('Known numeric SM unchanged when only memory metric missing',lambda:audit_recovery(b))
    c=recover_row('5 3218655 C 3 2 - - - - - 0 python',10,11,Good());assert c['framebuffer_MiB']==1980
    check('Missing framebuffer requires actual same-PID memory query',lambda:audit_recovery(c))
    for label,line in [('wrongGPU','6 3218655 C - 2 - - - - 1980 0 python'),('corruptKnownMetric','5 3218655 C - 101 - - - - 1980 0 python'),('garbled','5 3218655 C broken 2 - - - - 1980 0 python'),('noMissingField','5 3218655 C 3 2 - - - - 1980 0 python')]:
        check('Reject '+label,lambda line=line:recover_row(line,10,11,Good()),ValueError)
    class Stale(Good):
        def fresh(self,pid,start,end):return {'samples':[{'pid':pid,'timestamp_us':int((start-.1)*1e6),'SM':0,'memory':0}]}
    class Future(Good):
        def fresh(self,pid,start,end):return {'samples':[{'pid':pid,'timestamp_us':int((end+.1)*1e6),'SM':0,'memory':0}]}
    class OtherPID(Good):
        def fresh(self,pid,start,end):return {'samples':[{'pid':pid+1,'timestamp_us':int((start+.5)*1e6),'SM':0,'memory':0}]}
    for label,backend in [('stale',Stale()),('future',Future()),('otherPID',OtherPID())]:check('Reject '+label+' fallback',lambda b=backend:recover_row(raw,10,11,b),ValueError)
    tampered=copy.deepcopy(a);tampered['SM']=0;check('Missing metric cannot be silently zero-filled',lambda:audit_recovery(tampered),ValueError)
    tampered=copy.deepcopy(a);tampered['memory']=0;check('Existing valid metric cannot be replaced by fallback',lambda:audit_recovery(tampered),ValueError)
    class Missing(Good):
        def fresh(self,pid,start,end):raise Unobserved('No same-window numeric observation')
    check('NOT_FOUND remains explicitly unknown, never zero',lambda:recover_row(raw,10,11,Missing()),Unobserved)
    class Unsupported(Good):
        def fresh(self,pid,start,end):raise RuntimeError('NVML_NOT_SUPPORTED')
    check('Unsupported typed capability still fails closed',lambda:recover_row(raw,10,11,Unsupported()),RuntimeError)
    rows=[{'observed_unix':float(i),'supported':True,'SM':3,'memory':2,'framebuffer_MiB':1980,'pid':3218655} for i in range(301)]
    ideal=trace_metrics(rows,.1,299.9);assert ideal['coverage']==1
    check('Coverage uses actual continuous intervals, not sample-rate approximation',lambda:None)
    missing=copy.deepcopy(rows);missing[150].update(supported=False,SM=None,memory=None)
    m=trace_metrics(missing,.1,299.9);assert .996<m['coverage']<.997 and m['unknown_seconds']==1 and m['foreign_SM']['maximum']==100
    check('One unknown interval subtracts real coverage and enters100pct upper load',lambda:None)
    absent=copy.deepcopy(rows)
    for i in range(140,146):absent[i].update(supported=False,SM=None,memory=None)
    m=trace_metrics(absent,.1,299.9);assert m['coverage']<.99 and m['maximum_gap_seconds']>5
    check('Repeated missing observations exceed original99pct/5second gates',lambda:None)
    check('Stale latest valid metric still fails5seconds',lambda:validate_foreign_sample({'supported':True,'observed_unix':0,'SM':3},5.01),RuntimeError)
    check('Observed high load still stops owned work',lambda:validate_foreign_sample({'supported':True,'observed_unix':1,'SM':51},1),RuntimeError)
    check('Actual new GPU scope absent',lambda:require_authorization(ROOT),PermissionError)
    old=ROOT.parent/'v6_20261108_shared_GPU5';old_auth=json.loads((old/'GPU_SHARED_AUTHORITY.json').read_text(encoding='utf-8'))
    check('Old round authority cannot silently authorize replacements',lambda:validate_authorization(old_auth,'a'*64),PermissionError)
    for label,args in [('launch',[str(ROOT/'run_job.py'),'checkpoint_watchdog.py','B','baseline','--kind','GPU','--seconds','7860','--cores','4','--interactive-archive','--benchmark-case','0']),('freeze',[str(ROOT/'performance.py'),'freeze'])]:
        q=subprocess.run([sys.executable,'-B',*args],capture_output=True,text=True,timeout=15);assert q.returncode!=0 and 'Shared GPU admission has not been approved' in q.stderr
        (ROOT/'reports'/('unapproved-'+label+'.stderr')).write_text(q.stderr,encoding='utf-8');check('Actual '+label+' blocked before GPU registration',lambda:None)
    assert not list((ROOT/'reports').glob('benchmark-registration-*.json')) and not (ROOT/'PERFORMANCE_PROTOCOL.json').exists()
    record={'status':'PASS','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'checks':checks,'CPU_only':True,'GPU_work':False,'new_GPU_authority':False,'source_sha256':{n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in ['nvml_fallback.py','shared_gpu_policy.py','shared_gpu_entry.py']},'actual_wall_seconds':time.monotonic()-began}
    with (ROOT/'reports/TELEMETRY_REPAIR_CPU_CHECKS.json').open('x',encoding='utf-8') as f:json.dump(record,f,indent=2)
    with (ROOT/'reports/preparation-telemetry-repair-CPU-checks.json').open('x',encoding='utf-8') as f:json.dump({'aggregation_id':'framework-v7-telemetry-repair-CPU-checks','kind':'CPU','charged_seconds':time.monotonic()-began,'method':'Actual local adversarial telemetry/interval/authority tests, no GPU or scientific work.','science_credit':0},f,indent=2)
    print(json.dumps({'status':'PASS','checks':len(checks),'GPU_work':False,'new_round_authority_absent':True}))
if __name__=='__main__':main()
