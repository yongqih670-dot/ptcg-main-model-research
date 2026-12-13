from common import *
import ast
def main():
    p=R/'monitor_session.py';t=p.read_text(encoding='utf-8').replace('from window_sensor import Audit,CaptureFailure,capture,metrics','from window_sensor import Audit,CaptureFailure,capture,metrics\nfrom coverage_guard import strict_metrics')
    t=t.replace("passed=not primary", "strict=strict_metrics(samples,unknown,began,ended)\n    passed=strict['coverage']>=.99 and not primary")
    t=t.replace("'metrics':stats,", "'metrics':stats,'stricter_metrics':strict,")
    p.write_text(t,encoding='utf-8')
    p=R/'preflight.py';t=p.read_text(encoding='utf-8').replace('from admission import admit','from admission import admit\nfrom coverage_guard import strict_metrics')
    t=t.replace("passed=not primary", "strict=strict_metrics(samples,unknown,samples[0]['observed_mono'] if samples else None,samples[-1]['observed_mono'] if samples else None)\n    passed=strict['coverage']>=.99 and not primary")
    t=t.replace("'metrics':m,", "'metrics':m,'stricter_metrics':strict,")
    p.write_text(t,encoding='utf-8')
    p=R/'do_stage.py';t=p.read_text(encoding='utf-8').replace("'monitor_session.py','bounded_diagnostics.py'","'monitor_session.py','coverage_guard.py','bounded_diagnostics.py'");p.write_text(t,encoding='utf-8')
    for path in R.glob('*.py'):ast.parse(path.read_text(encoding='utf-8'),filename=str(path))
    save(R/'reports/RUNTIME_FINAL_SOURCE_HASHES.json',{p.name:sha(p) for p in R.glob('*.py')})
    print(json.dumps({'final_stricter_coverage_gate_added':True,'no_query_timeout_freshness_or_retry_relaxation':True}))
if __name__=='__main__':main()
