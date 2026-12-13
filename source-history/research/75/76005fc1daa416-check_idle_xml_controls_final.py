"""Adversarial actual-snapshot controls; no GPU registration or remote work."""
import ast,copy,hashlib,json,pathlib,subprocess,sys,time,xml.etree.ElementTree as ET
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from idle_gpu_sensor import interpret
from shared_gpu_policy import GPU
from performance import freeze

def main():
    began=time.monotonic();proof=json.loads(max((ROOT/'reports').glob('ACTUAL_IDLE_XML-*.json')).read_text())
    assert proof['returncode']==0 and proof['result']['status']=='PASS'
    empty=proof['result']['idle_GPU4_snapshots'][0]['raw'];foreign=proof['result']['GPU5_foreign_raw']
    unit='ptcg-framework-v8-control-test.service';gpu5={**GPU,'index':5,'uuid':'GPU-00000000-0000-0000-0000-12b9377cbe7e'}
    checks=[]
    assert interpret(empty)['foreign_process_count']==0;checks.append('actual_complete_empty_GPU4_inventory')
    def reject(name,raw,change,expected=None,owned=unit):
        row=copy.deepcopy(raw);change(row)
        try:interpret(row,owned,expected)
        except (ValueError,RuntimeError,MemoryError,ET.ParseError,TypeError):checks.append(name);return
        raise AssertionError('Unsafe XML accepted: '+name)
    def change_xml(row,change):
        document=ET.fromstring(row['xml']);change(document);row['xml']=ET.tostring(document,encoding='unicode')
    reject('actual_foreign_CUDA_process_rejected',foreign,lambda row:None,gpu5)
    owned=copy.deepcopy(foreign)
    for identity in owned['identities'].values():identity['cgroup']='0::/system.slice/'+unit
    assert interpret(owned,unit,gpu5)['owned_GPU_MiB']>0;checks.append('offline_owned_nonempty_XML_path_preserves_numeric_memory')
    reject('unknown_processes_node_not_empty',empty,lambda row:change_xml(row,lambda doc:setattr(doc.find('gpu/processes'),'text','N/A')))
    reject('missing_process_inventory',empty,lambda row:change_xml(row,lambda doc:doc.find('gpu').remove(doc.find('gpu/processes'))))
    reject('wrong_UUID',empty,lambda row:change_xml(row,lambda doc:setattr(doc.find('gpu/uuid'),'text','wrong')))
    reject('changed_driver',empty,lambda row:change_xml(row,lambda doc:setattr(doc.find('driver_version'),'text','other')))
    reject('unknown_free_memory_never_zero',empty,lambda row:change_xml(row,lambda doc:setattr(doc.find('gpu/fb_memory_usage/free'),'text','N/A')))
    reject('physical_free_reserve',empty,lambda row:change_xml(row,lambda doc:setattr(doc.find('gpu/fb_memory_usage/free'),'text','20000 MiB')))
    reject('nonzero_returncode',empty,lambda row:row.update(returncode=1))
    reject('stale_capture',empty,lambda row:row.update(observed_unix=row['capture_started_unix']+5.01))
    reject('identity_lookup_failure',foreign,lambda row:row.update(identity_errors={'3218655':'FileNotFoundError'}),gpu5)
    reject('missing_PID_birth_evidence',foreign,lambda row:row.update(identities={}),gpu5)
    reject('cgroup_substring_is_foreign',owned,lambda row:[v.update(cgroup='0::/system.slice/x'+unit) for v in row['identities'].values()],gpu5)
    reject('foreign_graphics_process_rejected',foreign,lambda row:change_xml(row,lambda doc:setattr(doc.find('gpu/processes/process_info/type'),'text','G')),gpu5)
    reject('unavailable_owned_memory_never_zero',owned,lambda row:change_xml(row,lambda doc:setattr(doc.find('gpu/processes/process_info/used_memory'),'text','N/A')),gpu5)
    reject('owned_memory_over10GiB',owned,lambda row:change_xml(row,lambda doc:setattr(doc.find('gpu/processes/process_info/used_memory'),'text','10241 MiB')),gpu5)
    reject('duplicate_process',owned,lambda row:change_xml(row,lambda doc:doc.find('gpu/processes').append(copy.deepcopy(doc.find('gpu/processes/process_info')))),gpu5)
    reject('malformed_XML',empty,lambda row:row.update(xml='<nvidia_smi_log>'))
    reject('invalid_birth_identity',owned,lambda row:[v.update(start_ticks=0) for v in row['identities'].values()],gpu5)
    # Exercise actual admission entry points while authority is absent.
    assert not (ROOT/'GPU_SHARED_AUTHORITY.json').exists() and not (ROOT/'FORWARD_BENCHMARK_AUTHORITY.json').exists()
    before=list((ROOT/'reports').glob('benchmark-registration-*.json'))
    try:freeze()
    except PermissionError:checks.append('actual_freeze_rejected_without_new_direct_authority')
    else:raise AssertionError('Unapproved GPU4 freeze accepted')
    result=subprocess.run([sys.executable,'-B',str(ROOT/'run_job.py'),'checkpoint_watchdog.py','B','baseline','--kind','GPU','--seconds','7860','--reserve-gib','6','--cores','4','--interactive-archive','--benchmark-case','0'],capture_output=True,text=True,timeout=10)
    assert result.returncode!=0 and 'has not been approved' in result.stderr and before==list((ROOT/'reports').glob('benchmark-registration-*.json'));checks.append('actual_GPU_launcher_rejected_before_registration')
    original=ROOT.parent/'v4_20261107/runtime.py';oldtree=ast.parse(original.read_bytes());newtree=ast.parse((ROOT/'runtime.py').read_bytes())
    def without_guard(tree):return ast.dump(ast.Module(body=[node for node in tree.body if not isinstance(node,ast.FunctionDef) or node.name!='guard'],type_ignores=[]),include_attributes=False)
    assert without_guard(oldtree)==without_guard(newtree);checks.append('every_other_numerical_native_PPO_runtime_AST_exact')
    local=next(n for n in ast.parse((ROOT/'ticket_scope.py').read_bytes()).body if isinstance(n,ast.FunctionDef) and n.name=='validate_authority')
    remote=next(n for n in ast.parse((ROOT/'remote_job.py').read_bytes()).body if isinstance(n,ast.FunctionDef) and n.name=='validate_authority')
    assert ast.dump(local,include_attributes=False)==ast.dump(remote,include_attributes=False);checks.append('local_remote_scope_validators_exact')
    row={'status':'PASS','checks':checks,'check_count':len(checks),'actual_owned_GPU_work':False,'actual_GPU5_foreign_XML_rejected':True,'offline_owned_context_fixture_explicitly_synthetic':True,'new_GPU_authority':False,'source_sha256':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ['idle_gpu_sensor.py','shared_gpu_entry.py','shared_gpu_policy.py','runtime.py','ticket_scope.py','remote_job.py','run_job.py']},'CPU_seconds':time.monotonic()-began}
    with (ROOT/'reports/IDLE_XML_CPU_CHECKS_FINAL.json').open('x',encoding='utf-8') as handle:json.dump(row,handle,indent=2)
    with (ROOT/'reports/preparation-idle-XML-checks-final.json').open('x',encoding='utf-8') as handle:json.dump({'aggregation_id':'framework-v8-idle-XML-checks-final','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0},handle,indent=2)
    print(json.dumps({'status':'PASS','checks':len(checks),'actual_GPU_work':False,'new_GPU_authority':False}))
if __name__=='__main__':main()
