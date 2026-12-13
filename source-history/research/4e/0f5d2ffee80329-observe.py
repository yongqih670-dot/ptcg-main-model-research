"""Read only this one registered diagnostic service; never changes a process."""
import json,pathlib,shlex,subprocess,time,uuid
R=pathlib.Path(__file__).resolve().parent
CODE=r'''
import json,os,pathlib,signal,subprocess,sys,time
signal.alarm(12)
P=json.loads(sys.stdin.readline(10000));root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'root':str(root),'uid':1005,'project_id':'00000000-0000-0000-0000-4000ec5b6d9f'}
case=P['case'];assert case.startswith('monitor-v17-') and '/' not in case and '..' not in case
folder=root/'engineering'/case;ticket=json.loads((folder/'ticket-GPU.json').read_text());unit=ticket['unit']
assert ticket['case']==case and ticket['manifest_sha256']==P['manifest_sha256'] and unit=='ptcg-monitor-v17-'+case[-10:]+'-gpu.service'
q=subprocess.run(['systemctl','--user','show',unit,'--property=MainPID,ControlGroup,InvocationID,ActiveState,Result,ExecMainStatus,MemoryCurrent,MemoryPeak,CPUUsageNSec'],capture_output=True,text=True,timeout=3,check=True)
out={'properties':dict(s.split('=',1) for s in q.stdout.splitlines() if '=' in s),'at_mono':time.monotonic(),'server_files_written':0,'GPU_work_allocated_by_observer':False}
p=folder/'packet/diagnostic-progress.json'
if p.exists():out['progress']=json.loads(p.read_text())
p=folder/'packet/GPU-monitor/query-diagnostics.jsonl'
if p.exists():
 with p.open('rb') as f:first=json.loads(f.readline(1024*1024))
 out['monitor_elapsed_seconds']=time.monotonic()-first['start_mono']
 out['diagnostic_average_bytes_per_second']=p.stat().st_size/max(1,out['monitor_elapsed_seconds'])
 with p.open('rb') as f:f.seek(max(0,p.stat().st_size-65536));lines=f.read(65536).splitlines()
 rows=[]
 for line in lines:
  try:rows.append(json.loads(line))
  except ValueError:pass
 valid=[r['sample'] for r in rows if r.get('event')=='complete_inventory']
 if valid:out['latest_complete_inventory_age_seconds']=time.monotonic()-valid[-1]['observed_mono'];out['latest_owned_GPU_MiB']=valid[-1]['owned_GPU_MiB']
 out['diagnostic_bytes_so_far']=p.stat().st_size
p=folder/'packet/GPU-monitor/monitor-result.json'
if p.exists():
 value=json.loads(p.read_text());out['terminal_monitor']={k:v for k,v in value.items() if k in ['status','primary_error','secondary_errors','metrics','query_count','worker_returncode','all_query_children_reaped']}
print(json.dumps(out))
'''
def main():
    stamp=uuid.uuid4().hex[:8];started=time.monotonic()
    payload={'case':json.loads((R/'reports/CASE.json').read_text())['case'],'manifest_sha256':json.loads((R/'reports/deploy-result.json').read_text())['manifest_sha256']}
    cmd=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(CODE)]
    try:
        q=subprocess.run(cmd,input=json.dumps(payload)+'\n',capture_output=True,text=True,timeout=18)
        report={'returncode':q.returncode,'stdout':q.stdout,'stderr':q.stderr,'server_files_written':0}
        (R/'reports'/('observation-'+stamp+'.json')).write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(q.stdout if q.returncode==0 else json.dumps(report))
    finally:(R/'reports'/('CPU-observation-'+stamp+'.json')).write_text(json.dumps({'kind':'CPU','seconds':time.monotonic()-started,'method':'Actual read-only own-unit observation wall; no GPU allocation, no other process actions'}),encoding='utf-8')
if __name__=='__main__':main()
