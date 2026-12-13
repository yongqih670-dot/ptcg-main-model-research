"""One bounded read-only snapshot for the current foreground controller."""
import datetime,json,pathlib,psutil,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1]
def main():
    began=time.process_time();p=ROOT/'reports';now=datetime.datetime.now(datetime.timezone.utc);phase=json.loads((p/'VERIFIED_FRAMEWORK_PROGRESS.json').read_text(encoding='utf-8'))['phase']
    registrations=[json.loads(f.read_text(encoding='utf-8')) for f in sorted(p.glob('benchmark-registration-*.json'))]
    row={'at':now.isoformat(),'RAM_GiB':round(psutil.virtual_memory().available/2**30,2),'registrations':len(registrations),'phase':phase}
    if phase=='FIXED_NEW_B4' and registrations:
        case=registrations[-1]['run_case'];result=subprocess.run([sys.executable,'-B',str(p/'observe_shared_job.py'),case],capture_output=True,text=True,timeout=40)
        row.update(case=case,variant=registrations[-1]['variant'])
        if result.returncode:row['readonly_observation_error']=result.stderr[-800:]
        else:
            actual=json.loads(result.stdout);row.update(unit=actual.get('properties'),GPU=actual.get('ticket_GPU_index'),latest=actual.get('latest_durable_point'),progress=actual.get('engineering-progress.json'),shared_load=actual.get('shared-load-latest.json'),shared_trace_bytes=actual.get('shared_raw_trace_bytes_so_far'),owned_RSS_peak=actual.get('owned_RSS_peak'))
            row.update(shared_samples=actual.get('shared_samples_so_far'),shared_fallbacks=actual.get('shared_fallbacks_so_far'),shared_unknown=actual.get('shared_unknown_so_far'))
            if actual.get('stderr_tail'):row['stderr_tail']=actual['stderr_tail'][-1400:]
            if actual.get('shared-load-summary.json'):row['shared_summary']=actual['shared-load-summary.json']
    if phase not in ['SEAL_ALL_FEES','FINAL_ACCEPTANCE','FINITE_COMPLETION_TERMINAL']:
        stamp=now.strftime('%Y%m%dT%H%M%S%fZ')
        fee={'aggregation_id':'framework-v7-controller-snapshot-'+stamp,'kind':'CPU','charged_seconds':time.process_time()-began,'method':'Actual current controller process CPU; read-only SSH child wall has its separate original receipt. No waiting charged twice.','science_credit':0}
        with (p/('preparation-controller-snapshot-'+stamp+'.json')).open('x',encoding='utf-8') as f:json.dump(fee,f,indent=2)
    print(json.dumps(row),flush=True)
if __name__=='__main__':main()
