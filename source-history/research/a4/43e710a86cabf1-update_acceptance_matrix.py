"""Keep old checks distinct from actual new control and missing performance."""
import datetime,json,pathlib,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new
def main():
    began=time.monotonic();v4=ROOT.parent/'v4_20261107';v8=ROOT.parent/'v8_20261108_idle_GPU4'
    original=read(v4/'reports/LOCAL_CHECKS.json')
    v3=ROOT.parent/'v3_20261106T151420Z'
    original21=read(v3/'reports/LOCAL_CHECKS.json')
    assert original21['status']=='PASS' and len(original21['tests'])==21 and all(x['status']=='PASS' for x in original21['tests'])
    assert original['status']=='PASS' and len(original['tests'])==30 and all(x['status']=='PASS' for x in original['tests'])
    assert {x['test'] for x in original21['tests']}<={x['test'] for x in original['tests']}
    exact={}
    for arm in ['baseline','candidate']:
        count=0
        for path in (v4/arm).rglob('*'):
            if path.is_file() and '__pycache__' not in path.parts:
                assert path.read_bytes()==(ROOT/arm/path.relative_to(v4/arm)).read_bytes();count+=1
        exact[arm]=count
    cpu=read(ROOT/'reports/ACTUAL_CPU_ARCHIVE_TAIL_ACCEPTANCE.json')
    rows=[
        {'item':'Original21 dynamic component checks plus9 subsequent checks','status':'PASS_REUSED_UNCHANGED_COMPONENTS','evidence':str(v4/'reports/LOCAL_CHECKS.json'),'sha256':sha(v4/'reports/LOCAL_CHECKS.json'),'original21_evidence_sha256':sha(v3/'reports/LOCAL_CHECKS.json'),'accepted_total':30,'new_full_driver_performance_claim':False},
        {'item':'Both complete inherited execution/input trees','status':'BYTE_EXACT','file_counts':exact},
        {'item':'Original native, full8335 CPU/CUDA parity and two genuine cold points','status':'PASS_CORRECTNESS_ONLY','evidence':str(v8/'reports/FROZEN_PROTOCOL_INVALIDATION.json'),'sha256':sha(v8/'reports/FROZEN_PROTOCOL_INVALIDATION.json'),'old_GPU_timing_case_remains_invalid':True},
        {'item':'New bounded archive reserve and terminal-event regressions','status':'PASS','evidence':str(ROOT/'reports/CPU_TAIL_CONTROL_REGRESSIONS.json'),'sha256':sha(ROOT/'reports/CPU_TAIL_CONTROL_REGRESSIONS.json')},
        {'item':'Actual CPU full-size zero-update archive tail with800s watchdog','status':cpu['status'],'evidence':str(ROOT/'reports/ACTUAL_CPU_ARCHIVE_TAIL_ACCEPTANCE.json'),'sha256':sha(ROOT/'reports/ACTUAL_CPU_ARCHIVE_TAIL_ACCEPTANCE.json'),'CPU_cache_policy_explicit_not_GPU_timing':True},
        {'item':'Fresh complete fixed-GPU4 B4 performance at15pct','status':'HELD_NEW_SCOPE_AUTHORITY_REQUIRED','old_failed_B0_never_substituted':True},
        {'item':'Formal enablement','status':'HOLD_DEFAULT_OFF'}]
    save_new(ROOT/'reports/ACCEPTANCE_MATRIX.json',{'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'items':rows,'scientific_credit':0,'production_activated':False})
    save_new(ROOT/'reports/preparation-acceptance-matrix.json',{'aggregation_id':'framework-v9-acceptance-matrix','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
    print(json.dumps({'status':'CORRECTNESS_AND_CONTROL_ACCEPTED_PERFORMANCE_HELD','inherited_dynamic_checks':21,'unchanged_trees':exact}))
if __name__=='__main__':main()
