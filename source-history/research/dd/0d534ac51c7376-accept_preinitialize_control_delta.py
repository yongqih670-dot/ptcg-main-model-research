"""Append the tested preconnection-only delta; preserve the prior CPU proof."""
import ast,hashlib,json,pathlib,runpy,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new,PROJECT

def main():
    began=time.monotonic();base=read(ROOT/'reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE.json')
    cpu=read(ROOT/'reports/PREINITIALIZE_CPU_ACCEPTANCE.json');actual=read(ROOT/'reports/PREINITIALIZE_REAL_READONLY_ACCEPTANCE.json')
    assert cpu['status']==actual['status']=='PASS' and cpu['wrapper_sha256']==actual['wrapper_sha256']==sha(ROOT/'ssh_preinitialize.py')
    changed={name for name,digest in base['accepted_control_source_sha256'].items() if sha(ROOT/name)!=digest}
    assert changed=={'run_job.py','control_binding.py','performance_legacy.py'},changed
    helpers=runpy.run_path(str(ROOT/'reports/check_control_differences.py'))
    old=PROJECT/read(ROOT/'PARENT_REFERENCE.json')['parent_revision']
    before,_=helpers['timed_tail'](old/'run_job.py');after,_=helpers['timed_tail'](ROOT/'run_job.py')
    assert before==after,'Successful timed body drift outside explicitly tested safety-only relay'
    tree=ast.parse((ROOT/'run_job.py').read_bytes())
    bootstrap=next(n.value.value for n in ast.walk(tree) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='bootstrap' for t in n.targets))
    assert hashlib.sha256(bootstrap.encode()).hexdigest()==actual['bootstrap_sha256']
    result={**base,'certificate_file':'reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE_v2.json',
            'supersedes_immutable_CPU_proof_sha256':sha(ROOT/'reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE.json'),
            'accepted_control_source_sha256':{name:sha(ROOT/name) for name in [*base['accepted_control_source_sha256'],'ssh_preinitialize.py']},
            'actual_CPU_evidence_sha256':{**base['actual_CPU_evidence_sha256'],**{name:sha(ROOT/name) for name in ['reports/PREINITIALIZE_CPU_ACCEPTANCE.json','reports/PREINITIALIZE_REAL_READONLY_ACCEPTANCE.json']}},
            'additional_control_only_delta':{'files':sorted(changed),'new_file':'ssh_preinitialize.py','read_only_preinitializations_max':3,'same_original_case_and_deadline':True,'only_transport_client_clock_updated':True,'packet_and_ACK_bytes_otherwise_exact':True,'never_retry_after_packet_delivery':True,'new_GPU_work':False,'all_seconds_inside_original_job_charge':True},
            'successful_timed_body_AST_exact_after_explicit_control_normalization':True,'new_GPU_authority':False,'science_credit':0}
    save_new(ROOT/'reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE_v2.json',result)
    from control_binding import verify
    proof=verify(ROOT);assert proof['certificate_file']=='reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE_v2.json'
    import performance_legacy as legacy
    draft=read(ROOT/'FORWARD_BENCHMARK_AUTHORITY.DRAFT.json')
    bindings={arm:legacy.qualification_binding(old/'reports'/('job-'+draft['qualified_cases'][arm])) for arm in ('A','B')}
    assert all(row['exact_execution_and_input_files']==539 for row in bindings.values())
    save_new(ROOT/'reports/QUALIFIED_INPUT_AND_MATH_REUSE_v2.json',{'status':'PASS','bindings':bindings,'exact_files_per_arm':539,'no_new_GPU_authority':True,'prior_proof_sha256':sha(ROOT/'reports/QUALIFIED_INPUT_AND_MATH_REUSE.json')})
    save_new(ROOT/'reports/preparation-preinitialize-control-acceptance.json',{'aggregation_id':'framework-v8-preinitialize-control-acceptance','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
    print(json.dumps({'status':'PASS','exact_input_execution_files_per_arm':539,'bounded_preinitializations':3,'post_delivery_retries':0,'new_GPU_authority':False}))
if __name__=='__main__':main()
