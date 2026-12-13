"""Finite resource stop, exact owned diagnostic child only; no retry."""
import json,pathlib,shlex,subprocess,time,uuid
R=pathlib.Path(__file__).resolve().parent
CODE=r'''
import json,os,pathlib,signal,subprocess,sys,time
signal.alarm(15)
P=json.loads(sys.stdin.readline(10000));root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'root':str(root),'uid':1005,'project_id':'00000000-0000-0000-0000-4000ec5b6d9f'}
case=P['case'];assert case.startswith('monitor-v17-') and '/' not in case and '..' not in case
folder=root/'engineering'/case;ticket=json.loads((folder/'ticket-GPU.json').read_text());unit=ticket['unit']
assert ticket['case']==case and ticket['manifest_sha256']==P['manifest_sha256'] and unit=='ptcg-monitor-v17-'+case[-10:]+'-gpu.service'
def props():
 q=subprocess.run(['systemctl','--user','show',unit,'--property=MainPID,ControlGroup,InvocationID'],capture_output=True,text=True,timeout=3,check=True)
 return dict(s.split('=',1) for s in q.stdout.splitlines() if '=' in s)
initial=props();assert initial['InvocationID']==P['InvocationID'] and initial['MainPID']==P['MainPID']
packet=folder/'packet';log=packet/'GPU-monitor/query-diagnostics.jsonl'
with log.open('rb') as f:first=json.loads(f.readline(1024*1024))
elapsed=time.monotonic()-first['start_mono'];progress=json.loads((packet/'diagnostic-progress.json').read_text());size=log.stat().st_size
projected=size/elapsed*(900+elapsed-progress['elapsed_seconds'])
cpu=(packet/'preflight/query-diagnostics.jsonl').stat().st_size
assert projected>64*2**20 or projected+cpu+4*2**20>64*2**20
path=pathlib.Path('/sys/fs/cgroup')/initial['ControlGroup'].lstrip('/')
pids=set(int(x) for p in path.rglob('cgroup.procs') for x in p.read_text().split())
if (path/'cgroup.procs').exists():pids.update(map(int,(path/'cgroup.procs').read_text().split()))
targets=[]
for pid in pids:
 proc=pathlib.Path('/proc')/str(pid)
 try:
  args=(proc/'cmdline').read_bytes().split(b'\x00')
  stat=(proc/'stat').read_text().rsplit(')',1)[1].split()
  if str(packet/'gpu_load.py').encode() in args:
   assert proc.stat().st_uid==1005 and int(stat[1])==int(initial['MainPID'])
   assert unit in (proc/'cgroup').read_text().strip().split('/')
   targets.append({'pid':pid,'start_ticks':int(stat[19]),'parent_PID':int(stat[1])})
 except FileNotFoundError:pass
assert len(targets)==1,targets
receipt={'status':'PREEMPTIVE_STOP_DIAGNOSTIC_RETAINED_BYTE_FORECAST','at_unix':time.time(),'at_mono':time.monotonic(),
 'initial':initial,'target':targets[0],'observed_log_bytes':size,'monitor_elapsed_seconds':elapsed,'load_elapsed_seconds':progress['elapsed_seconds'],
 'projected_GPU_log_bytes_at_frozen_target':projected,'preflight_log_bytes':cpu,'frozen_Audit_limit_bytes':64*2**20,'frozen_archive_total_limit_bytes':64*2**20,
 'reason':'Diagnostic output sizing was insufficient. Stop before capacity guard failure instead of spending remaining GPU time; no change to frozen code, no second GPU validation.',
 'native_signal':15,'only_owned_GPU_load_child':True,'GPU_validation_pass':False,'new_attempts_authorized':0}
with (folder/'PREEMPTIVE_RESOURCE_STOP.json').open('x') as f:json.dump(receipt,f,indent=2);f.flush();os.fsync(f.fileno())
assert props()==initial
proc=pathlib.Path('/proc')/str(targets[0]['pid'])
assert int((proc/'stat').read_text().rsplit(')',1)[1].split()[19])==targets[0]['start_ticks']
os.kill(targets[0]['pid'],signal.SIGTERM)
print(json.dumps(receipt))
'''
def main():
    began=time.monotonic();stamp=uuid.uuid4().hex[:8]
    # Both independent observations bound the same InvocationID/MainPID.
    observations=[json.loads(p.read_text()) for p in sorted((R/'reports').glob('observation-*.json'))]
    states=[json.loads(o['stdout'])['properties'] for o in observations if o['returncode']==0]
    assert states and len({(s['MainPID'],s['InvocationID']) for s in states})==1
    state=states[-1]
    payload={'case':json.loads((R/'reports/CASE.json').read_text())['case'],'manifest_sha256':json.loads((R/'reports/deploy-result.json').read_text())['manifest_sha256'],**{k:state[k] for k in ['MainPID','InvocationID']}}
    cmd=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(CODE)]
    try:
        q=subprocess.run(cmd,input=json.dumps(payload)+'\n',capture_output=True,text=True,timeout=20)
        (R/'reports/PREEMPTIVE_RESOURCE_STOP_WIRE.json').write_text(json.dumps({'returncode':q.returncode,'stdout':q.stdout,'stderr':q.stderr},indent=2),encoding='utf-8')
        print(q.stdout if q.returncode==0 else q.stderr)
        if q.returncode:raise RuntimeError('Stop not delivered; original finite unit guard remains in force, no generic kill')
    finally:(R/'reports'/('CPU-owned-stop-'+stamp+'.json')).write_text(json.dumps({'kind':'CPU','seconds':time.monotonic()-began,'method':'Actual exact-owned resource-stop support; original GPU controller wall remains independently fully charged'}),encoding='utf-8')
if __name__=='__main__':main()
