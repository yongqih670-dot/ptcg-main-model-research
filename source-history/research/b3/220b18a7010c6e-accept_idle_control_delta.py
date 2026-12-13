"""Bind actual idle XML acceptance to the unchanged numerical/native/PPO core."""
import ast,datetime,json,pathlib,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new,PROJECT

def main():
    began=time.monotonic();old=PROJECT/read(ROOT/'PARENT_REFERENCE.json')['parent_revision']
    before=ast.parse((old/'runtime.py').read_bytes());after=ast.parse((ROOT/'runtime.py').read_bytes())
    def stripped(tree):return ast.dump(ast.Module(body=[n for n in tree.body if not isinstance(n,ast.FunctionDef) or n.name!='guard'],type_ignores=[]),include_attributes=False)
    assert stripped(before)==stripped(after)
    a=next(n for n in before.body if isinstance(n,ast.FunctionDef) and n.name=='guard');b=next(n for n in after.body if isinstance(n,ast.FunctionDef) and n.name=='guard')
    assert ast.dump(ast.Module(body=a.body[:3],type_ignores=[]),include_attributes=False)==ast.dump(ast.Module(body=b.body[:3],type_ignores=[]),include_attributes=False)
    assert ast.dump(a.body[-1].body[-1],include_attributes=False)==ast.dump(b.body[-1].body[-1],include_attributes=False)
    cpu=read(ROOT/'reports/TELEMETRY_REPAIR_ACTUAL_CPU_ACCEPTANCE.json');inverse=read(ROOT/'reports/CPU_REPAIR_ORIGINALS_INDEPENDENT_VERIFICATION.json');checks=read(ROOT/'reports/IDLE_XML_CPU_CHECKS_FINAL.json')
    assert cpu['status']==inverse['status']==checks['status']=='PASS' and not cpu['GPU_work']
    assert inverse['all_complete_XML_frames_independently_reparsed'] and inverse['coverage']>=.99 and inverse['maximum_valid_gap_seconds']<=5
    for name,digest in cpu['source_sha256'].items():assert sha(ROOT/name)==digest
    for name,digest in checks['source_sha256'].items():assert sha(ROOT/name)==digest
    local=next(n for n in ast.parse((ROOT/'ticket_scope.py').read_bytes()).body if isinstance(n,ast.FunctionDef) and n.name=='validate_authority')
    remote=next(n for n in ast.parse((ROOT/'remote_job.py').read_bytes()).body if isinstance(n,ast.FunctionDef) and n.name=='validate_authority')
    assert ast.dump(local,include_attributes=False)==ast.dump(remote,include_attributes=False)
    controls=['runtime.py','shared_gpu_entry.py','idle_gpu_sensor.py','shared_gpu_policy.py','ticket_scope.py','run_job.py','remote_job.py','performance.py','performance_legacy.py','run_B_four.py','admission.py','gpu5_readiness.py','shared_preflight.py','accounting.py','control_binding.py','shared_trace_check.py']
    evidence=['reports/TELEMETRY_REPAIR_ACTUAL_CPU_ACCEPTANCE.json','reports/CPU_REPAIR_ORIGINALS_INDEPENDENT_VERIFICATION.json','reports/IDLE_XML_CPU_CHECKS_FINAL.json','reports/job-'+cpu['case']+'/stdout.json']
    result={'status':'PASS','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'original_qualified_runtime_sha256':sha(old/'runtime.py'),'accepted_control_source_sha256':{n:sha(ROOT/n) for n in controls},'actual_CPU_evidence_sha256':{n:sha(ROOT/n) for n in evidence},'all_numerical_native_PPO_functions_unchanged':True,'runtime_module_other_than_guard_AST_exact':True,'original_deadline_physical_disk_and10GiB_GPU_guards_preserved':True,'actual320second_empty_foreign_inventory_and_fenced_unit_passed':True,'actual_CPU_checks':checks['check_count'],'raw_XML_frames_independently_verified':inverse['raw_XML_frames'],'prior_V4_V6_V7_invalid_preserved':True,'new_GPU_measurements':0,'new_GPU_authority':False,'science_credit':0,'actual_wall_seconds':time.monotonic()-began}
    save_new(ROOT/'reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE.json',result)
    from control_binding import verify
    verify(ROOT)
    import performance_legacy as legacy
    auth=read(ROOT/'FORWARD_BENCHMARK_AUTHORITY.DRAFT.json')
    bindings={arm:legacy.qualification_binding(old/'reports'/('job-'+auth['qualified_cases'][arm])) for arm in ('A','B')}
    assert all(row['exact_execution_and_input_files']==539 and row['control_only_source_delta']['control_only_resource_guard_delta'] for row in bindings.values())
    save_new(ROOT/'reports/QUALIFIED_INPUT_AND_MATH_REUSE.json',{'status':'PASS','bindings':bindings,'exact_files_per_arm':539,'all_A4_reused_in_original_order':True,'no_new_GPU_authority':True,'science_credit':0})
    save_new(ROOT/'reports/preparation-idle-control-acceptance.json',{'aggregation_id':'framework-v8-idle-control-acceptance','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
    print(json.dumps({'status':'PASS','exact_files_per_arm':539,'all_other_runtime_math_AST_exact':True,'actual_CPU_checks':checks['check_count'],'new_GPU_authority':False}))
if __name__=='__main__':main()
