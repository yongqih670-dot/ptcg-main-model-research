"""Single foreground preparation, freeze, fixed B4 and full closure executor."""
import datetime,json,pathlib,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new,PROJECT,freeze,check_sources
from accounting import availability,pending,parent_hours

def main():
    if (PROJECT/'research/autonomy/job.lock').exists() or (ROOT/'PERFORMANCE_PROTOCOL.json').exists():raise ValueError('Never duplicate an active/frozen start')
    from control_binding import verify
    verify(ROOT)
    for name,script,bound in [('FULL_GPU4_IDLE_300','shared_preflight.py',350),('FRESH_FULL_B4_CAPACITY','admission.py',400)]:
        print(json.dumps({'phase':name,'new_GPU_started':False}),flush=True)
        with (ROOT/'reports'/('start-'+name+'.stdout')).open('x',encoding='utf-8') as out,(ROOT/'reports'/('start-'+name+'.stderr')).open('x',encoding='utf-8') as err:
            result=subprocess.run([sys.executable,'-B',str(ROOT/script)],stdout=out,stderr=err,timeout=bound)
        if result.returncode:raise RuntimeError('Preserve failed pre-registration stage; no GPU ticket started: '+name)
    admission=read(ROOT/'reports/FRESH_B4_ADMISSION.json')
    if not admission['ready_for_new_GPU_case']:raise RuntimeError('Fresh resource admission not ready; keep approved scope without any GPU registration')
    # Bill preparation wall once. Every controlled job, readonly sampling and
    # local regression receipt already recorded is subtracted, including their
    # wall-time lower bounds. No idle or job wall gets counted twice.
    started=read(ROOT/'reports/PREPARATION_STARTED.json')['at_unix'];wall=time.time()-started
    _,components=pending();already=sum(x['seconds'] for x in components if x['kind']=='CPU')
    save_new(ROOT/'reports/preparation-unwrapped-activation.json',{'aggregation_id':'framework-v10-unwrapped-activation','kind':'CPU','charged_seconds':max(0,wall-already),'method':'Conservative whole active preparation interval less every separately billed CPU child/preflight/admission/regression receipt; no duplicate job time.','interval_start_unix':started,'interval_end_unix':time.time(),'gross_wall_seconds':wall,'already_billed_seconds_excluded':already,'science_credit':0})
    protocol=freeze();check_sources(protocol)
    save_new(ROOT/'reports/FROZEN_START_BOUNDARY_CHECKS.json',{'status':'PASS','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'protocol_sha256':sha(ROOT/'PERFORMANCE_PROTOCOL.json'),'ordinary_and_scope_hours_available':availability(planning_api_version=4),'new_order':protocol['order'],'all_original_A_reused':len(protocol['historical_A_rows']),'CPU_capacity_and_new_scope_source_checks_passed':True,'source_files':len(protocol['source_files']),'complete_decoded_packet_bytes':sum(x['bytes'] for x in protocol['source_files'].values())+(ROOT/'PERFORMANCE_PROTOCOL.json').stat().st_size,'science_credit':0})
    row={'status':'FROZEN_FORWARD_B4_RUNNING_IN_SINGLE_FOREGROUND_EXECUTOR','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'revision':str(ROOT),'protocol_sha256':sha(ROOT/'PERFORMANCE_PROTOCOL.json'),'authority_sha256':sha(ROOT/'FORWARD_BENCHMARK_AUTHORITY.json'),'old_results_failures_costs_unchanged':True,'no_scientific_training':True,'no_Goal_chat_agent_heartbeat':True}
    save_new(ROOT/'reports/FOREGROUND_START.json',row)
    (ROOT/'reports/CURRENT_EXECUTION_CONTINUATION.json').write_text(json.dumps(row,indent=2),encoding='utf-8')
    print(json.dumps(row),flush=True)
    result=subprocess.run([sys.executable,'-B',str(ROOT/'complete_forward_framework.py')])
    raise SystemExit(result.returncode)
if __name__=='__main__':main()
