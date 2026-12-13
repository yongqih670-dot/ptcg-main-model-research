"""CPU-only real XML: idle GPU4 accepted; real foreign GPU5 rejected."""
import base64,datetime,hashlib,json,pathlib,shlex,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from accounting import availability

def main():
    if availability(planning_api_version=4)['CPU']*3600<120:raise RuntimeError('Keep ordinary/final CPU reserves')
    code="import base64,types,sys,json,subprocess,time,signal,resource,os\nsignal.alarm(20);resource.setrlimit(resource.RLIMIT_AS,(128*2**20,128*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})\n"
    for name in ('shared_gpu_policy.py','idle_gpu_sensor.py'):
        data=(ROOT/name).read_bytes();module=name.removesuffix('.py')
        code+=f"m=types.ModuleType({module!r});sys.modules[{module!r}]=m;exec(compile(base64.b64decode({base64.b64encode(data).decode()!r}),{name!r},'exec'),m.__dict__)\n"
    code+="""from idle_gpu_sensor import capture,interpret,parse_xml,process_identity
from shared_gpu_policy import GPU
snapshots=[]
for index in range(3):
 raw=capture();sample=interpret(raw);snapshots.append({'raw':raw,'sample':sample});time.sleep(1)
q=subprocess.run(['nvidia-smi','-q','-x','-i','5'],capture_output=True,text=True,timeout=2,check=True)
gpu5={**GPU,'index':5,'uuid':'GPU-00000000-0000-0000-0000-12b9377cbe7e'}
parsed=parse_xml(q.stdout,gpu5);assert parsed['processes']
raw5={'returncode':0,'xml':q.stdout,'capture_started_unix':time.time(),'observed_unix':time.time(),'identities':{str(row['pid']):process_identity(row['pid']) for row in parsed['processes']},'identity_errors':{}}
try:interpret(raw5,'ptcg-framework-v8-nonexistent.service',gpu5)
except RuntimeError as error:foreign_rejected=str(error)
else:raise AssertionError('Real foreign CUDA process was accepted')
print(json.dumps({'status':'PASS','idle_GPU4_snapshots':snapshots,'GPU5_foreign_raw':raw5,'foreign_process_rejected':foreign_rejected,'GPU_allocations':0,'server_files_written':0}))
"""
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ');began=time.monotonic()
    cmd=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(code)]
    try:
        result=subprocess.run(cmd,capture_output=True,text=True,timeout=25)
        proof={'returncode':result.returncode,'stderr':result.stderr[-2000:],'result':json.loads(result.stdout) if result.returncode==0 else None,'source_sha256':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ('shared_gpu_policy.py','idle_gpu_sensor.py')}}
        with (ROOT/'reports'/('ACTUAL_IDLE_XML-'+stamp+'.json')).open('x',encoding='utf-8') as handle:json.dump(proof,handle,indent=2)
        if result.returncode:raise RuntimeError('Preserve failed actual read-only XML probe: '+result.stderr[-1500:])
        print(json.dumps({'status':proof['result']['status'],'actual_idle_GPU4_snapshots':len(proof['result']['idle_GPU4_snapshots']),'real_GPU5_foreign_process_rejected':True,'GPU_work':False,'proof_file':'reports/ACTUAL_IDLE_XML-'+stamp+'.json'}))
    finally:
        with (ROOT/'reports'/('preparation-actual-idle-xml-'+stamp+'.json')).open('x',encoding='utf-8') as handle:json.dump({'aggregation_id':'framework-v8-actual-idle-xml-'+stamp,'kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0},handle,indent=2)
if __name__=='__main__':main()
