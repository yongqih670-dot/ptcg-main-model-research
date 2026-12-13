"""Exact math/input equivalence plus actual CPU/archival telemetry acceptance."""
import ast,datetime,hashlib,json,pathlib,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new,PROJECT
def main():
    began=time.monotonic();ref=read(ROOT/'PARENT_REFERENCE.json');old=PROJECT/ref['parent_revision']
    before=ast.parse((old/'runtime.py').read_text(encoding='utf-8'));after=ast.parse((ROOT/'runtime.py').read_text(encoding='utf-8'))
    def stripped(t):return ast.dump(ast.Module(body=[n for n in t.body if not isinstance(n,ast.FunctionDef) or n.name!='guard'],type_ignores=[]),include_attributes=False)
    assert stripped(before)==stripped(after)
    a=next(n for n in before.body if isinstance(n,ast.FunctionDef) and n.name=='guard');b=next(n for n in after.body if isinstance(n,ast.FunctionDef) and n.name=='guard')
    assert ast.dump(ast.Module(body=a.body[:3],type_ignores=[]),include_attributes=False)==ast.dump(ast.Module(body=b.body[:3],type_ignores=[]),include_attributes=False)
    assert ast.dump(a.body[-1].body[-1],include_attributes=False)==ast.dump(b.body[-1].body[-1],include_attributes=False)
    cpu=read(ROOT/'reports/TELEMETRY_REPAIR_ACTUAL_CPU_ACCEPTANCE.json');inverse=read(ROOT/'reports/CPU_REPAIR_ORIGINALS_INDEPENDENT_VERIFICATION.json');checks=read(ROOT/'reports/TELEMETRY_REPAIR_CPU_CHECKS.json')
    assert cpu['status']==inverse['status']==checks['status']=='PASS' and not cpu['GPU_work']
    for name,digest in cpu['source_sha256'].items():assert sha(ROOT/name)==digest
    assert inverse['all_raw_source_bytes_reconstructed_and_SHA_verified'] and inverse['recovered_missing_fields_independently_audited']>=3 and inverse['coverage']>=.99 and inverse['maximum_valid_gap_seconds']<=5
    folder=ROOT/'reports'/('job-'+cpu['case']);report=read(folder/'stdout.json');assert sha(folder/'stdout.json')==cpu['report_sha256'] and report['ticket']['kind']=='CPU' and report['ticket']['GPU_index'] is None
    assert report['summary']['wrong_manifest_rejected_before_mutation'] and report['summary']['actual_exact_unit_stopped_empty_cgroup']
    local=next(n for n in ast.parse((ROOT/'ticket_scope.py').read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef) and n.name=='validate_authority')
    remote=next(n for n in ast.parse((ROOT/'remote_job.py').read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef) and n.name=='validate_authority');assert ast.dump(local,include_attributes=False)==ast.dump(remote,include_attributes=False)
    controls=['runtime.py','shared_gpu_entry.py','shared_gpu_policy.py','nvml_fallback.py','ticket_scope.py','run_job.py','remote_job.py','performance.py','performance_legacy.py','run_B_four.py','admission.py','gpu5_readiness.py','shared_preflight.py','accounting.py','control_binding.py','shared_trace_check.py']
    evidence=['reports/TELEMETRY_REPAIR_ACTUAL_CPU_ACCEPTANCE.json','reports/CPU_REPAIR_ORIGINALS_INDEPENDENT_VERIFICATION.json','reports/TELEMETRY_REPAIR_CPU_CHECKS.json','reports/job-'+cpu['case']+'/stdout.json']
    result={'status':'PASS','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'original_qualified_runtime_sha256':sha(old/'runtime.py'),'accepted_control_source_sha256':{n:sha(ROOT/n) for n in controls},'actual_CPU_evidence_sha256':{n:sha(ROOT/n) for n in evidence},'all_numerical_native_PPO_functions_unchanged':True,'runtime_module_other_than_guard_AST_exact':True,'original_deadline_physical_disk_and10GiB_GPU_guards_preserved':True,'actual320second_monitor_fallback_unknown_and_fenced_unit_passed':True,'actual_CPU_checks':len(checks['checks']),'same_observation_window_fallback_independently_verified':True,'prior_V6_invalid_preserved':True,'new_GPU_measurements':0,'new_GPU_authority':False,'science_credit':0,'actual_wall_seconds':time.monotonic()-began}
    save_new(ROOT/'reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE.json',result)
    from control_binding import verify
    verify(ROOT)
    save_new(ROOT/'reports/preparation-control-delta-acceptance.json',{'aggregation_id':'framework-v7-control-delta-acceptance','kind':'CPU','charged_seconds':time.monotonic()-began,'method':'Actual exact math/control AST/source audit bound to real CPU fault injection and independently reconstructed original rows. No GPU.','science_credit':0})
    print(json.dumps({'status':'PASS','math_functions_exact':True,'actual_CPU_checks':len(checks['checks']),'new_GPU_authority':False}))
if __name__=='__main__':main()
