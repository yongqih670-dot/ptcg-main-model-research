"""Exercise the real old/new report loop with isolated eight-case unit fixtures."""
import copy,datetime,importlib.util,json,sys,time
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import performance as current
import final_state_check
started=time.monotonic()
backup=max((ROOT/'reports').glob('before-final-case-environment-guard-*'))
manifest=current.read(backup/'manifest.json')
old_path=backup/'active-performance.py'
assert current.sha(old_path)==manifest['before_files']['active']['sha256']
spec=importlib.util.spec_from_file_location('original_report_before_environment_fix',old_path)
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
sources={arm:ROOT/'reports'/('job-'+case) for arm,case in [('A','framework-v4-20261107T030632Z-f225d94804'),('B','framework-v4-20261107T035132Z-7c9182e2fc')]}
actual={a:current.read(p/'stdout.json') for a,p in sources.items()}
archives={a:current.read(p/'archive-receipt.json') for a,p in sources.items()}
receipts={a:current.read(p/'receipt.json') for a,p in sources.items()}
protocol={'environment':actual['A']['summary']['environment'],'initial_archive_cache_by_arm':{a:{'policy':v['initial_cache_policy'],'hashes':v['initial_cache_hashes']} for a,v in archives.items()}}
for value in actual.values():current.check_actual_environment(value['summary'],protocol)

def exercise(module,changed_index=None):
    mapping={str(ROOT/'PERFORMANCE_PROTOCOL.json'):protocol};registrations=[];captured=[]
    for index,item in enumerate(current.ORDER):
        arm=item['arm'];name='PURE_LOCAL_ENVIRONMENT_UNIT_FIXTURE_'+str(index)
        registration=ROOT/'reports'/('UNIT_REGISTRATION_'+str(index)+'.json');registrations.append(registration)
        mapping[str(registration)]={'arm':arm,'variant':item['variant'],'index':index,'run_case':name}
        folder=ROOT/'reports'/('job-'+name)
        raw=copy.deepcopy(actual[arm]);raw['summary']['variant']=item['variant']
        if index==changed_index:raw['summary']['environment']['torch']='SYNTHETIC_CHANGED_VERSION_FOR_NEGATIVE_UNIT_TEST'
        mapping[str(folder/'stdout.json')]=raw
        mapping[str(folder/'receipt.json')]=receipts[arm]
        mapping[str(folder/'archive-receipt.json')]=archives[arm]
    with patch.object(module,'ROOT',ROOT),patch.object(module,'read',side_effect=lambda path:mapping[str(path)]),patch.object(module,'check_sources'),patch.object(module,'registrations',return_value=registrations),patch.object(module,'sha',return_value='0'*64),patch.object(module,'save_new',side_effect=lambda path,value:captured.append(value)),patch.object(final_state_check,'compare',return_value={'gates':{},'unit_fixture_only':True}):
        value=module.report()
    assert len(value['rows'])==8 and len(captured)==1
    return value

old_failed_open=exercise(old,7)
assert len(old_failed_open['rows'])==8
accepted=exercise(current)
rejected=[]
for index in (0,7):
    try:exercise(current,index)
    except ValueError as error:
        assert 'Actual environment drift' in str(error);rejected.append(index)
    else:raise AssertionError('Changed environment was accepted at '+str(index))
assert not (ROOT/'PERFORMANCE_PROTOCOL.json').exists()
assert not (ROOT/'reports/FINAL_PERFORMANCE.json').exists()
assert not (ROOT/'FORWARD_BENCHMARK_AUTHORITY.json').exists()
result={'status':'PASS','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'original_A_B_environment_exact':True,'original_report_loop_reproduced_missing_last_case_guard':True,'new_real_report_loop_accepts_eight_unchanged_environment_unit_fixtures':True,'new_real_report_loop_rejected_changed_case_indices':rejected,'pure_unit_fixtures_not_measurements':True,'actual_performance_results_created':0,'tickets_registrations_or_authority_created':0,'no_GPU_or_server_used':True,'old_report_source_sha256':current.sha(old_path),'new_report_source_sha256':current.sha(ROOT/'performance.py'),'test_source_sha256':current.sha(Path(__file__)),'actual_test_seconds':time.monotonic()-started}
with (ROOT/'reports/FINAL_CASE_ENVIRONMENT_GUARD_CHECK.json').open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2)
print(json.dumps(result))
