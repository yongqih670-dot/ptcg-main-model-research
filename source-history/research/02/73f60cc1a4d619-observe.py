"""Bounded read-only own-unit progress; final evidence requires closed originals."""
from common import *
CODE=r'''
import json,os,pathlib,resource,signal,subprocess,sys,time,zlib
signal.alarm(20);resource.setrlimit(resource.RLIMIT_AS,(256*2**20,256*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
P=json.loads(sys.stdin.readline(10000));root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'root':str(root),'uid':1005,'project_id':'00000000-0000-0000-0000-4000ec5b6d9f'}
case=P['case'];assert case.startswith('monitor-v18-') and '/' not in case and '..' not in case
folder=root/'engineering'/case;ticket=json.loads((folder/'ticket-GPU.json').read_text());assert ticket['case']==case and ticket['manifest_sha256']==P['manifest_sha256']
unit='ptcg-monitor-v18-'+case[-10:]+'-gpu.service';assert ticket['unit']==unit
q=subprocess.run(['systemctl','--user','show',unit,'--property=MainPID,ControlGroup,InvocationID,ActiveState,Result,ExecMainStatus,MemoryCurrent,MemoryPeak'],capture_output=True,text=True,timeout=3)
out={'at_mono':time.monotonic(),'properties':dict(s.split('=',1) for s in q.stdout.splitlines() if '=' in s),'server_files_written':0,'GPU_allocated_by_observer':False}
packet=folder/'packet'
progress=packet/'diagnostic-progress.json'
if progress.exists():out['load_progress']=json.loads(progress.read_text())
trace=packet/'GPU-monitor/query-diagnostics.jsonl.gz'
if trace.exists():
 decoder=zlib.decompressobj(16+zlib.MAX_WBITS);pending=b'';latest=None;queries=complete=failures=0;first=None;previous=None;maximum_gap=0;decoded=0;readbytes=0;started=time.monotonic()
 with trace.open('rb') as f:
  while True:
   data=f.read(65536)
   if not data:break
   readbytes+=len(data);delay=readbytes/(4*2**20)-(time.monotonic()-started)
   if delay>0:time.sleep(delay)
   while data:
    block=decoder.decompress(data,2*2**20);data=decoder.unconsumed_tail;pending+=block;decoded+=len(block)
    assert len(pending)<=3*2**20 and decoded<=256*2**20
    lines=pending.split(b'\n');pending=lines.pop()
    for line in lines:
     row=json.loads(line)
     if row['event']=='query':
      queries+=1;failures+=int(bool(row.get('primary_error')))
      if first is None:first=row['start_mono']
     else:
      complete+=1;latest=row['sample']
      if previous is not None:maximum_gap=max(maximum_gap,latest['observed_mono']-previous)
      previous=latest['observed_mono']
 out.update(observed_query_records=queries,observed_complete_inventories=complete,query_failures_observed=failures,maximum_observed_gap_seconds=maximum_gap,
  diagnostic_decoded_bytes=decoded,diagnostic_physical_bytes=trace.stat().st_size,closed_gzip_eof_observed=decoder.eof,
  latest_inventory_age_seconds=time.monotonic()-latest['observed_mono'] if latest else None,owned_GPU_MiB=latest['owned_GPU_MiB'] if latest else None,
  monitor_elapsed_seconds=time.monotonic()-first if first else None)
summary=packet/'GPU-monitor/monitor-result.json'
if summary.exists():
 value=json.loads(summary.read_text());out['terminal_monitor']={k:v for k,v in value.items() if k not in ['samples','unknown_intervals']}
print(json.dumps(out))
'''
if __name__=='__main__':
    spec=read(R/'reports/NEW_SOURCE.json');out=readonly_rpc(CODE,spec,'own-GPU-progress',25);print(json.dumps(out))
