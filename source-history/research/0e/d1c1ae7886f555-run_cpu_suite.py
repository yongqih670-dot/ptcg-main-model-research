"""Fresh official-script processes only. One final attempt, no test path injection."""
import argparse,datetime,json,os,subprocess,sys,time
from pathlib import Path
import psutil
from cpu_scope import ROOT,PROJECT,read,save,guard,paid

def run(stage,batch):
    scope=guard(reserve=600 if stage=='formal' else 90)
    if stage=='formal':
        save(ROOT/'reports/FORMAL_START.json',{'attempt':1,'maximum_seconds':600,'UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'monotonic':time.monotonic()})
    else:
        if (ROOT/'SOURCE_FREEZE.json').exists() or batch not in (1,2):raise ValueError('At most two development batches before freeze')
    if (PROJECT/'research/autonomy/job.lock').exists():raise RuntimeError('Concurrent controlled job')
    owner={'pid':os.getpid(),'created':psutil.Process().create_time(),'task_id':scope['task_id'],'kind':'CPU_CONTROL_ENTRY_'+stage,'science_credit':0}
    save(PROJECT/'research/autonomy/job.lock',owner)
    folder=ROOT/'reports'/(('formal' if stage=='formal' else 'development-'+str(batch)));folder.mkdir();started=time.monotonic();results=[];error=None
    try:
        scenarios=('normal','missing_file','bad_sha','bad_ACK_identity','missing_terminal','primary_and_cleanup')
        for scenario in scenarios:
            guard();remaining=600-(time.monotonic()-started)
            if remaining<30:raise TimeoutError('Single final CPU job hard600s')
            target=folder/scenario;command=[sys.executable,'-B',str(ROOT/'round_controller.py'),'--cpu-control-check','--scenario',scenario,'--output',str(target),'--stage',stage]
            before=time.monotonic();p=subprocess.run(command,cwd=PROJECT,capture_output=True,text=True,encoding='utf-8',timeout=min(30,remaining))
            save(folder/(scenario+'-native.json'),{'argv':command,'cwd':str(PROJECT),'returncode':p.returncode,'stdout':p.stdout,'stderr':p.stderr,'wall_seconds':time.monotonic()-before,'no_PYTHONPATH_or_modules_injected':True})
            detail=read(target/'RESULT.json') if (target/'RESULT.json').exists() else None
            expected=scenario=='normal';passed=detail is not None and ((p.returncode==0 and detail['status']=='PASS_CPU_ORIGINAL_ARCHIVE_EXIT' and detail['completion_marker_written']) if expected else (p.returncode!=0 and detail['status']=='REJECTED' and not detail['completion_marker_written']))
            if scenario=='normal' and passed:
                receipt=read(target/'MANDATORY_ARCHIVE_COMPLETE.json');marker=read(target/'CPU_REQUIRED_COMPLETE.json')
                passed=receipt['early_completion_rejected'] and receipt['actual_after_file_delay_seconds']>=.15 and marker['end_monotonic_ns']>=marker['archive_durable_monotonic_ns'] and all(not x['alive'] for x in detail['session_report']['owned_process_terminal_proof'])
            if not expected and passed:
                reason=detail['primary_error']['error'];required={'missing_file':'Retained original changed','bad_sha':'Raw chunk integrity','bad_ACK_identity':'Frozen ACK identity mismatch','missing_terminal':'before expected event','primary_and_cleanup':'Raw chunk integrity'}[scenario]
                passed=required in reason and detail['peer_entry'] is not None and detail['session_report'] is not None and detail['session_report']['hello'] is not None
            if scenario=='missing_terminal' and passed:passed=detail['normal_native_exit']==0 and detail['file_ended_monotonic_ns'] is not None
            if scenario=='primary_and_cleanup' and passed:passed='Raw chunk integrity' in detail['primary_error']['error'] and any(x['stage']=='synthetic_cleanup_fixture' for x in detail['secondary_errors'])
            if detail is not None and detail['session_report'] is not None:passed=passed and all(not x['alive'] for x in detail['session_report']['owned_process_terminal_proof'])
            results.append({'check':scenario,'passed':bool(passed),'evidence':str(target/'RESULT.json'),'actual_native_exit':p.returncode,'fixture_kind':'REAL_ORIGINAL_POSITIVE' if expected else 'EXPLICIT_SYNTHETIC_NEGATIVE_WITH_REAL_SUBPROCESS'})
        for name,args in [('GPU_role_refused',['GPU']),('CPU_GPU_flag_refused',['--cpu-control-check','--kind','GPU'])]:
            command=[sys.executable,'-B',str(ROOT/'round_controller.py'),*args];p=subprocess.run(command,cwd=PROJECT,capture_output=True,text=True,encoding='utf-8',timeout=10)
            save(folder/(name+'.json'),{'argv':command,'returncode':p.returncode,'stdout':p.stdout,'stderr':p.stderr,'before_any_resource_launch':True})
            results.append({'check':name,'passed':p.returncode!=0,'evidence':str(folder/(name+'.json')),'fixture_kind':'ACTUAL_OFFICIAL_ENTRY_CAPABILITY_REFUSAL'})
        p=subprocess.run([sys.executable,'-B','-m','unittest','-v','session_regressions'],cwd=ROOT,capture_output=True,text=True,encoding='utf-8',timeout=min(60,max(1,600-(time.monotonic()-started))))
        save(folder/'SESSION_REGRESSIONS.json',{'returncode':p.returncode,'stdout':p.stdout,'stderr':p.stderr,'scope':'Ten affected protocol fixture checks from the prior39; synthetic UID1005 is protocol data, not a new GPU/remote identity claim.'})
        results.append({'check':'ten_affected_session_protocol_regressions','passed':p.returncode==0 and 'Ran 10 tests' in p.stderr,'evidence':str(folder/'SESSION_REGRESSIONS.json'),'fixture_kind':'EXISTING_SYNTHETIC_PROTOCOL_REGRESSIONS_REAL_PROCESSES'})
        success=all(x['passed'] for x in results) and time.monotonic()-started<600
        save(folder/'SUITE_RESULT.json',{'status':'PASS' if success else 'FAIL','checks':results,'wall_seconds':time.monotonic()-started,'stage':stage,'formal_attempt':1 if stage=='formal' else None,'no_GPU_no_SSH_no_science':True})
        print(json.dumps({'stage':stage,'status':'PASS' if success else 'FAIL','checks':len(results),'seconds':time.monotonic()-started}))
        return 0 if success else 1
    except BaseException as e:
        error=e;save(folder/'DRIVER_EXCEPTION.json',{'type':type(e).__name__,'error':str(e),'partial_checks':results});raise
    finally:
        elapsed=time.monotonic()-started
        save(ROOT/'reports'/('preparation-'+stage+('-'+str(batch) if stage!='formal' else '')+'.json'),{'aggregation_id':'v24-'+stage+'-'+str(batch),'kind':'CPU','charged_seconds':elapsed,'one_formal_attempt':stage=='formal','maximum_seconds':600,'error':None if error is None else str(error)})
        lock=PROJECT/'research/autonomy/job.lock'
        if read(lock)==owner:lock.unlink()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--stage',choices=['development','formal'],required=True);p.add_argument('--batch',type=int,default=1);a=p.parse_args();sys.exit(run(a.stage,a.batch))
