"""One finite foreground executor: authorized fixed eight, originals, and closeout."""
import argparse,datetime,json,subprocess,sys,time
from pathlib import Path
from performance import ROOT,read,save_new,check_sources,registrations,sha
from accounting import availability

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--label',required=True);args=parser.parse_args()
    if not args.label.isdecimal():raise ValueError('A new immutable numeric executor label is required')
    project=ROOT.parents[4];prefix='authorized-completion-'+args.label
    journal=ROOT/'reports'/('VERIFIED_FRAMEWORK_PROGRESS-'+prefix+'.json')
    if journal.exists():raise ValueError('Never overwrite or restart a prior executor')
    if (project/'research/autonomy/job.lock').exists():raise ValueError('Current owned job must finish first')
    protocol=read(ROOT/'PERFORMANCE_PROTOCOL.json');check_sources(protocol)
    from ticket_scope import bounds
    policy=read(project/'research/autonomy/policy.json')
    authorized=bounds(int(policy['execution']['job_wall_hours_max']*3600),ROOT)
    if authorized['whole_seconds']!=8100 or protocol['new_ticket_policy']['scope_exception']!=authorized['authority']:raise ValueError('Exact direct-user scoped frozen ticket binding required')
    if registrations():raise ValueError('Never restart a partly executed fixed eight')
    started=time.monotonic();active_cpu_started=time.process_time();maximum=29*3600;stage=0

    def publish(phase,**fields):
        nonlocal stage
        value={'phase':phase,'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'elapsed_seconds':time.monotonic()-started,'maximum_seconds':maximum,'science_credit':0,**fields}
        save_new(ROOT/'reports'/f'{prefix}-stage-{stage:03d}.json',value);stage+=1
        journal.write_text(json.dumps(value,indent=2),encoding='utf-8');print(json.dumps(value),flush=True)

    def run(name,script,arguments=(),seconds=1800,bill_local_CPU=False):
        check_sources(protocol)
        if time.monotonic()-started+seconds>maximum:raise TimeoutError('Finite completion window cannot cover the next bounded stage')
        if bill_local_CPU and availability(planning_api_version=4)['CPU']*3600<seconds+60:raise RuntimeError('Ordinary CPU closure bound would enter the protected final reserve')
        publish(name,command=[script,*arguments],stage_bound_seconds=seconds)
        began=time.monotonic()
        try:
            with (ROOT/'reports'/f'{prefix}-{name}.stdout').open('x',encoding='utf-8') as out,(ROOT/'reports'/f'{prefix}-{name}.stderr').open('x',encoding='utf-8') as err:
                result=subprocess.run([sys.executable,'-B',str(ROOT/script),*arguments],stdout=out,stderr=err,cwd=project,timeout=seconds)
        finally:
            if bill_local_CPU:
                save_new(ROOT/'reports'/f'preparation-{prefix}-{name}.json',{'aggregation_id':'framework-v4-'+prefix+'-'+name,'kind':'CPU','charged_seconds':time.monotonic()-began,'method':'Actual finite local/read-only CPU stage wall time; original controlled server-job receipts are counted separately, never duplicated.','science_credit':0})
        if result.returncode:raise RuntimeError('Bounded stage failed; preserve all evidence and stop: '+name)

    try:
        publish('AUTHORIZED_FIXED_EIGHT_AND_CLOSEOUT_STARTED',protocol_sha256=sha(ROOT/'PERFORMANCE_PROTOCOL.json'),authority_sha256=sha(ROOT/'FORWARD_BENCHMARK_AUTHORITY.json'))
        batch_bound=sum(4*x['bounded_case_seconds'] for x in protocol['cost_forecast'].values())+8*360+60
        run('FIXED_EIGHT','run_frozen_eight.py',seconds=batch_bound)
        if len(registrations())!=8 or not read(ROOT/'reports/FROZEN_BATCH_TERMINAL.json')['complete']:raise ValueError('Actual complete fixed eight is required')
        run('PERFORMANCE_AND_FULL_FINAL_STATE','performance.py',['report'],bill_local_CPU=True)
        performance=read(ROOT/'reports/FINAL_PERFORMANCE.json')
        publish('ALL_EIGHT_MEASURED_RESULT',status=performance['status'],gates=performance['gates'],B_reduction=performance['B_reduction'],A_regression=performance['A_regression'])
        archives_done=False
        for label in ('2','3'):
            run('ALL_ORIGINAL_SOURCE_ARCHIVES_'+label,'run_source_archival_queue.py',['--label',label],seconds=4*3600+30)
            result=read(ROOT/'reports'/('VERIFIED_FRAMEWORK_PROGRESS-source-archive-'+label+'.json'))
            if result['phase']=='CURRENT_ORIGINAL_SOURCE_ARCHIVAL_QUEUE_COMPLETE' and result['remaining']==0:archives_done=True;break
            if result['phase']!='FINITE_ARCHIVAL_QUEUE_WINDOW_COMPLETE':raise RuntimeError('Unexpected original-source archival terminal; no blind retry')
        if not archives_done:raise RuntimeError('Finite original-source queue windows ended; preserve completed originals and stop for review')
        run('FINAL_ARCHIVAL_METADATA','seal_archive_metadata.py',seconds=1850,bill_local_CPU=True)
        run('INDEPENDENT_ALL_ORIGINAL_HASHES','finalize_archives.py',seconds=1850,bill_local_CPU=True)
        if performance['status']=='PERFORMANCE_PASS' and performance['passed']:
            run('CONDITIONAL_FORWARD_PACKAGE','release_tools.py',['--build'],bill_local_CPU=True)
        save_new(ROOT/'reports'/f'preparation-{prefix}-orchestrator.json',{'aggregation_id':'framework-v4-'+prefix+'-orchestrator','kind':'CPU','charged_seconds':time.process_time()-active_cpu_started,'method':'Actual foreground orchestrator CPU time; child work is billed by its own receipts and idle waits are not added.','science_credit':0})
        if availability(planning_api_version=4)['CPU']*3600<60:raise RuntimeError('Final bounded evidence audit cannot fit ordinary CPU budget')
        save_new(ROOT/'reports'/f'preparation-{prefix}-final-verification-allowance.json',{'aggregation_id':'framework-v4-'+prefix+'-final-verification-allowance','kind':'CPU','charged_seconds':60,'method':'Conservative prepaid sixty-second bound for cost sealing, final evidence audit, and terminal journal; actual elapsed retained separately and not added twice.','science_credit':0})
        final_started=time.monotonic()
        run('SEAL_ALL_COSTS','accounting.py',['--seal'],seconds=10)
        run('FINAL_ACCEPTANCE','final_report.py',seconds=max(1,60-(time.monotonic()-final_started)))
        final=read(ROOT/'FINAL_ACCEPTANCE.json')
        publish('FINITE_COMPLETION_TERMINAL',status=final['status'],production_runtime_activated=False,scientific_training_started=False,final_prepaid_audit_actual_seconds=time.monotonic()-final_started)
    except BaseException as error:
        publish('STOPPED_PRESERVE_ALL_RESULTS_FEES_AND_ORIGINALS',error_type=type(error).__name__,error=str(error));raise

if __name__=='__main__':main()
