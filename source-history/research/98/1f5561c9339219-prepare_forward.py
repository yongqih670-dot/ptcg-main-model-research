"""Preserve failed frozen bytes; derive a CPU-only unactivated candidate."""
import ast,hashlib,json,pathlib
R=pathlib.Path(__file__).resolve().parent;C=R/'forward_candidate'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    (C/'reports').mkdir(exist_ok=True)
    text=(R/'window_sensor.py').read_text(encoding='utf-8')
    left=text.index('class Audit:');right=text.index('def run_query(')
    new=text[:left]+'from bounded_diagnostics import Audit\n\n'+text[right:]
    (C/'window_sensor.py').write_text(new,encoding='utf-8')
    for name in ['sensor_reference.py','shared_gpu_policy.py']:(C/name).write_bytes((R/name).read_bytes())
    session=(R/'monitor_session.py').read_text(encoding='utf-8').replace("out/'query-diagnostics.jsonl'","out/'query-diagnostics.jsonl.gz'")
    session=session.replace("sum(r.get('event')=='query' for r in audit.records)",'audit.query_count')
    session=session.replace("all(r.get('reaped') and r.get('readers_joined') for r in audit.records if r.get('event')=='query')",'audit.all_query_children_reaped')
    (C/'monitor_session.py').write_text(session,encoding='utf-8')
    tests=(R/'test_window.py').read_text(encoding='utf-8').replace('import json,os,pathlib','import gzip,json,os,pathlib')
    tests=tests.replace("(tmp/'query-diagnostics.jsonl').read_text().splitlines()","gzip.decompress((tmp/'query-diagnostics.jsonl.gz').read_bytes()).decode().splitlines()")
    (C/'test_window.py').write_text(tests,encoding='utf-8')
    old={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(text).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
    updated={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(new).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
    for name in ['run_query','capture','metrics','CaptureFailure']:assert old[name]==updated[name]
    report={'status':'CPU_ONLY_UNACTIVATED_FORWARD_CANDIDATE','frozen_real_case_unchanged':True,
        'query_capture_error_identity_clock_and_coverage_functions_AST_identical':True,
        'diagnostic_decoded_stream_limit_MiB':128,'per_trace_physical_GiB_limit':32/1024,
        'retained_recent_diagnostics_MiB':2,'queue_records_max':16,'record_MiB_max':1,
        'lossless_gzip':True,'all_query_counters_accumulate_independently_of_recent_ring':True,
        'real_GPU_acceptance_pass':False,'no_automatic_GPU_retry_or_B4':True,
        'total_future_physical_trace_bound_MiB':64,'future_case_non_trace_growth_reserve_MiB':32,
        'future_archival_required':'Reuse accepted V15 bounded shards. Do not use the failed V17 aggregate64MiB all-files RPC for a worst-case64MiB trace plus other files.',
        'pre_admission_required':'Measure/forecast decoded volume from actual preflight query sizes with30pct margin AND enforce both physical/decoded quotas, boundedRAM/queue, project growth/free20GiB BEFORE any future GPU attempt.',
        'code_hashes':{p.name:sha(p) for p in C.glob('*.py')}}
    (C/'reports/FORWARD_SOURCE_DELTA.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report))
if __name__=='__main__':main()
