"""Bounded direct-NVML capability/timebase probe; no GPU allocations."""
import datetime,json,pathlib,shlex,subprocess,time
ROOT=pathlib.Path(__file__).resolve().parents[1]
CODE=r'''
import json,subprocess,time,signal
signal.alarm(10)
q=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,name,driver_version,memory.total,memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=5)
print(json.dumps({'at_unix':time.time(),'GPU_rows':[line for line in q.stdout.splitlines() if int(line.split(',')[0]) in [4,5,6,7]],'server_files_written':0,'GPU_allocations_or_training':0}))
'''
def main():
    began=time.monotonic();stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    cmd=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(CODE)]
    try:
        q=subprocess.run(cmd,capture_output=True,text=True,timeout=30);row={'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'returncode':q.returncode,'stderr':q.stderr[-2000:],'result':json.loads(q.stdout) if q.returncode==0 else None}
        (ROOT/'reports'/('GPU_CURRENT_READONLY-'+stamp+'.json')).write_text(json.dumps(row,indent=2),encoding='utf-8');print(json.dumps(row),flush=True)
        if q.returncode:raise RuntimeError('Read-only capability probe failed')
    finally:
        (ROOT/'reports'/('preparation-gpu-current-readonly-'+stamp+'.json')).write_text(json.dumps({'aggregation_id':'framework-v7-gpu-current-readonly-'+stamp,'kind':'CPU','charged_seconds':time.monotonic()-began,'method':'Actual finite direct NVML read-only capability/timebase check, no GPU allocation, training, server file or system change.','science_credit':0},indent=2),encoding='utf-8')
if __name__=='__main__':main()
