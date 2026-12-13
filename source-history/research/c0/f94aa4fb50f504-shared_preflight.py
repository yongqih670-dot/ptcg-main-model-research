"""One finite300second CPU-only, read-only external-load observation."""
import datetime,hashlib,json,pathlib,shlex,subprocess,time
ROOT=pathlib.Path(__file__).resolve().parent
CODE=r'''
import hashlib,json,os,pathlib,resource,signal,subprocess,time
signal.alarm(325);resource.setrlimit(resource.RLIMIT_AS,(128*2**20,128*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
project=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
assert project.resolve()==project and project.stat().st_uid==os.getuid()
assert json.loads((project/'.ptcg-owner.json').read_text())=={'root':str(project),'uid':os.getuid(),'project_id':'00000000-0000-0000-0000-4000ec5b6d9f'}
cmd=['nvidia-smi','-i','5','--query-gpu=index,uuid,name,driver_version,memory.total,memory.used,utilization.gpu,temperature.gpu,clocks.sm','--format=csv,noheader,nounits']
before=subprocess.run(cmd,capture_output=True,text=True,check=True,timeout=5).stdout.strip()
assert before.startswith('5, GPU-00000000-0000-0000-0000-12b9377cbe7e, NVIDIA GeForce RTX 4090 D, 615.71.09, 49140,')
q=subprocess.Popen(['nvidia-smi','pmon','-i','5','-s','um','-c','300','-d','1'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
rows=[];identities={};start=time.monotonic()
try:
 for line in q.stdout:
  if line.startswith('#') or not line.strip():continue
  parts=line.split();row={'observed_unix':time.time(),'raw':line.rstrip()}
  if len(parts)<12 or parts[0]!='5' or not parts[1].isdigit():raise ValueError('Unsupported pmon data')
  row.update(pid=int(parts[1]),sm_percent=int(parts[3]),memory_percent=int(parts[4]),framebuffer_MiB=int(parts[9]))
  proc=pathlib.Path('/proc')/parts[1];stat=(proc/'stat').read_text();ident={'uid':proc.stat().st_uid,'start_ticks':int(stat.rsplit(')',1)[1].split()[19])}
  if parts[1] in identities:assert identities[parts[1]]==ident
  identities[parts[1]]=ident;rows.append(row)
 q.wait(timeout=5);assert q.returncode==0 and len(rows)>=295
finally:
 if q.poll() is None:q.terminate();q.wait(timeout=5)
after=subprocess.run(cmd,capture_output=True,text=True,check=True,timeout=5).stdout.strip()
def stats(key):
 a=sorted(x[key] for x in rows);return {'minimum':a[0],'median':a[len(a)//2],'p95':a[min(len(a)-1,int(.95*len(a)))],'maximum':a[-1]}
print(json.dumps({'status':'READ_ONLY_LOAD_OBSERVED','at_unix':time.time(),'elapsed_seconds':time.monotonic()-start,'device_before':before,'device_after':after,'identities':identities,'samples':len(rows),'sm_percent':stats('sm_percent'),'memory_percent':stats('memory_percent'),'framebuffer_MiB':stats('framebuffer_MiB'),'raw_samples':rows,'server_files_written':0,'GPU_memory_allocated_or_training_steps':0}))
'''
def inspect():
    began=time.monotonic();stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(CODE)]
    try:
        result=subprocess.run(command,capture_output=True,text=True,timeout=335)
        if result.returncode:
            raise RuntimeError(result.stderr[-2500:])
        row=json.loads(result.stdout)
        (ROOT/'reports'/('GPU5_EXTERNAL_LOAD-'+stamp+'.json')).write_text(json.dumps(row,indent=2),encoding='utf-8')
        from shared_gpu_policy import require_authorization,validate_preflight
        proposal=require_authorization(ROOT);identities=validate_preflight(row)
        if identities!=proposal['observed_basis']['external_processes']:raise ValueError('External process identity changed since approved proposal')
        row['immutable_receipt']='GPU5_EXTERNAL_LOAD-'+stamp+'.json'
        (ROOT/'reports/FRESH_SHARED_LOAD.json').write_text(json.dumps(row,indent=2),encoding='utf-8')
        print(json.dumps({k:v for k,v in row.items() if k!='raw_samples'}),flush=True)
        return row
    finally:
        (ROOT/'reports'/('preparation-GPU5-load-'+stamp+'.json')).write_text(json.dumps({'aggregation_id':'framework-v6-GPU5-load-'+stamp,'kind':'CPU','charged_seconds':time.monotonic()-began,'method':'Entire actual finite300second one-core read-only pmon observation; no GPU workload or allocation, no wait exemption.','science_credit':0},indent=2),encoding='utf-8')
if __name__=='__main__':inspect()
