"""Bind real CPU isolation/monitor evidence to a resource-only runtime delta."""
import ast,datetime,hashlib,json,pathlib,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new,PROJECT
def main():
    began=time.monotonic();ref=read(ROOT/'PARENT_REFERENCE.json');old=PROJECT/ref['parent_revision']
    before=ast.parse((old/'runtime.py').read_text(encoding='utf-8'));after=ast.parse((ROOT/'runtime.py').read_text(encoding='utf-8'))
    def without_guard(tree):return ast.dump(ast.Module(body=[n for n in tree.body if not isinstance(n,ast.FunctionDef) or n.name!='guard'],type_ignores=[]),include_attributes=False)
    assert without_guard(before)==without_guard(after)
    a=next(n for n in before.body if isinstance(n,ast.FunctionDef) and n.name=='guard');b=next(n for n in after.body if isinstance(n,ast.FunctionDef) and n.name=='guard')
    assert ast.dump(ast.Module(body=a.body[:3],type_ignores=[]),include_attributes=False)==ast.dump(ast.Module(body=b.body[:3],type_ignores=[]),include_attributes=False)
    assert ast.dump(a.body[-1].body[-1],include_attributes=False)==ast.dump(b.body[-1].body[-1],include_attributes=False)
    cpu=read(ROOT/'reports/SHARED_MONITOR_ACTUAL_CPU_ACCEPTANCE.json');fence=read(ROOT/'reports/TERMINAL_DRAFT_ACTUAL_CPU_ACCEPTANCE.json')
    assert cpu['status']==fence['status']=='PASS' and cpu['GPU_work'] is False
    assert cpu['monitor_source_sha256']==sha(ROOT/'shared_gpu_entry.py') and cpu['policy_source_sha256']==sha(ROOT/'shared_gpu_policy.py')
    assert fence['draft_sha256']==sha(ROOT/'fenced_terminal_support.py')
    proof=read(ROOT/'reports'/('job-'+cpu['case'])/'stdout.json');assert sha(ROOT/'reports'/('job-'+cpu['case'])/'stdout.json')==cpu['report_sha256']
    assert proof['ticket']['kind']=='CPU' and proof['ticket']['GPU_index'] is None and proof['summary']['CUDA_visible']=='' and proof['summary']['monitor']['complete']
    tests=read(ROOT/'reports/SHARED_GPU_POLICY_MEASURED_CPU_CHECKS.json');assert tests['status']=='PASS' and tests['actual_GPU_tickets_or_jobs']==0
    assert tests['policy_source_sha256']==sha(ROOT/'shared_gpu_policy.py')
    controls=['runtime.py','shared_gpu_entry.py','shared_gpu_policy.py','ticket_scope.py','run_job.py','remote_job.py','performance.py','performance_legacy.py','run_B_four.py','admission.py','gpu5_readiness.py','shared_preflight.py','accounting.py','control_binding.py']
    evidence=['reports/SHARED_MONITOR_ACTUAL_CPU_ACCEPTANCE.json','reports/TERMINAL_DRAFT_ACTUAL_CPU_ACCEPTANCE.json','reports/SHARED_GPU_POLICY_MEASURED_CPU_CHECKS.json','reports/job-'+cpu['case']+'/stdout.json','reports/job-'+fence['case']+'/stdout.json']
    row={'status':'PASS','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'original_qualified_runtime_sha256':sha(old/'runtime.py'),'accepted_control_source_sha256':{n:sha(ROOT/n) for n in controls},'actual_CPU_evidence_sha256':{n:sha(ROOT/n) for n in evidence},'all_numerical_native_PPO_functions_unchanged':True,'runtime_module_other_than_guard_AST_exact':True,'original_deadline_physical_disk_and10GiB_GPU_guards_preserved':True,'actual_CPU_monitor_and_fenced_unit_passed':True,'actual_shared_policy_CPU_checks':len(tests['checks']),'new_GPU_jobs':0,'science_credit':0,'scope':'Only foreign-process resource admission/monitor control changes. bind/environment/input/model/native/FP32/PPO/Adam/RNG/replay code remains exact. Every timed B still repeats full frozen numerical and two-cold-point gates.','actual_wall_seconds':time.monotonic()-began}
    save_new(ROOT/'reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE.json',row)
    save_new(ROOT/'reports/preparation-control-only-source-acceptance.json',{'aggregation_id':'framework-v6-control-only-source-acceptance','kind':'CPU','charged_seconds':time.monotonic()-began,'method':'Actual control AST/source proof bound to real CPU cgroup/monitor evidence; no GPU work.','science_credit':0})
    print(json.dumps({'status':'PASS','actual_CPU_checks':len(tests['checks']),'runtime_math_functions_exact':True,'GPU_work':False}))
if __name__=='__main__':main()
