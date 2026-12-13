"""Finite CPU-only collection/interpretation on the real driver; no server writes."""
import base64,datetime,hashlib,json,pathlib,shlex,subprocess,time
ROOT=pathlib.Path(__file__).resolve().parent


def main():
    sources={name:(ROOT/name).read_bytes() for name in ('native_frame.py','native_reader.py')}
    code="import base64,types,sys,json,time,os,resource,signal\n"
    code+="signal.alarm(20);resource.setrlimit(resource.RLIMIT_AS,(128*2**20,128*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})\n"
    for name,data in sources.items():
        module=name.removesuffix('.py')
        code+=f"m=types.ModuleType({module!r});sys.modules[{module!r}]=m;exec(compile(base64.b64decode({base64.b64encode(data).decode()!r}),{name!r},'exec'),m.__dict__)\n"
    code+="""from native_reader import Reader
from native_frame import interpret
reader=Reader();rows=[]
try:
 for index in range(6):
  start=time.time()-1.3;e=reader.capture(start)
  try:result=interpret(e,3218655,start,e['observed_unix'],'ptcg-framework-v8-readonly.service',{'3218655':{'uid':1005,'start_ticks':93994767}});error=None
  except Exception as problem:result=None;error={'type':type(problem).__name__,'error':str(problem)}
  rows.append({'evidence':e,'interpretation':result,'error':error});time.sleep(1)
finally:reader.close()
print(json.dumps({'rows':rows,'GPU_allocations':0,'server_files_written':0,'real_owned_CUDA_context_present':False}))
"""
    began=time.monotonic();stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(code)]
    try:
        result=subprocess.run(command,capture_output=True,text=True,timeout=25)
        row={'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'returncode':result.returncode,'stderr':result.stderr[-2000:],
             'source_sha256':{k:hashlib.sha256(v).hexdigest() for k,v in sources.items()},
             'result':json.loads(result.stdout) if result.returncode==0 else None,
             'no_new_GPU_authority':True,'new_benchmark_authorized':False}
        with (ROOT/('REAL_DRIVER_READONLY-'+stamp+'.json')).open('x',encoding='utf-8') as handle:json.dump(row,handle,indent=2)
        print(json.dumps(row))
        if result.returncode:raise RuntimeError('Read-only actual-driver probe failed; preserve failed attempt')
    finally:
        with (ROOT/('preparation-readonly-'+stamp+'.json')).open('x',encoding='utf-8') as handle:
            json.dump({'aggregation_id':'framework-v8-readonly-'+stamp,'kind':'CPU','charged_seconds':time.monotonic()-began,'GPU_seconds':0,'science_credit':0},handle,indent=2)
if __name__=='__main__':main()
