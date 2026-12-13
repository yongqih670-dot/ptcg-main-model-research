"""Observe only the controller-registered invocation; never signal or launch."""
from pathlib import Path
import json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
state=read_json(ROOT/'research/autonomy/state.json')
run_id=sys.argv[1] if len(sys.argv)>1 else state['engineering_scopes']['framework_efficiency_v2']['run_ids'][-1]
assert run_id in state['engineering_scopes']['framework_efficiency_v2']['run_ids']
run=ROOT/'runs'/run_id;c=read_json(run/'config.json')
if not (run/'remote-job.json').exists():
    progress=read_json(run/'progress.json') if (run/'progress.json').exists() else {}
    manifest=read_json(run/'remote-training-manifest.json') if (run/'remote-training-manifest.json').exists() else {'files':[]}
    files=manifest['files'];index=progress.get('input_index',0)
    uploaded=sum(x['bytes'] for x in files[:index])+progress.get('bytes_done',0)
    total=sum(x['bytes'] for x in files)
    print(json.dumps({'run_id':run_id,'service_start_not_recorded':True,'stage':progress.get('stage'),
        'input_index':progress.get('input_index'),'raw_input_uploaded_bytes':uploaded,
        'total_raw_input_bytes':total,'input_percent':100*uploaded/total if total else None,
        'scientific_status':state['status'],'active_job':state.get('active_job')}))
    raise SystemExit(0)
lease=read_json(run/'remote-job.json')
assert lease['identity'] is not None
sources=read_json(run/'remote-source.json')
params={'lease':lease,'module_sha256':sources['ptcg_lab/systemd_job.py'],'manifest_sha256':sha256(run/'remote-training-manifest.json')}
code='P='+repr(params)+r'''
import pathlib,os,json,sys,hashlib,time
root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');l=P['lease'];job=root/'jobs'/l['run_id']
for p in [root,job,job/'control/ptcg_lab/systemd_job.py']:
 if p.is_symlink() or p.resolve()!=p or p.stat().st_uid!=os.getuid():raise ValueError('Own job identity differs')
if json.loads((job/'identity.json').read_text())!=l['identity']:raise ValueError('Invocation differs')
if hashlib.sha256((job/'control/ptcg_lab/systemd_job.py').read_bytes()).hexdigest()!=P['module_sha256']:raise ValueError('Control module differs')
if hashlib.sha256((job/'training-manifest.raw.json').read_bytes()).hexdigest()!=P['manifest_sha256']:raise ValueError('Manifest differs')
sys.path.insert(0,str(job/'control'));from ptcg_lab import systemd_job
boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip();props=systemd_job.inspect_service(l['unit'])
if systemd_job.identity(props,boot)!=l['identity']:raise ValueError('Same service invocation not proven')
files={}
for name in ['framework-v2-progress.json','framework-v2-result.json','framework-v2-fresh-result.json','framework-v2-performance-warm.json','framework-v2-performance-cold.json','trial-metrics.json','failure.json','resources.json']:
 p=job/name
 if p.exists():
  if p.is_symlink() or p.stat().st_uid!=os.getuid() or p.stat().st_size>256*1024:raise ValueError('Own bounded metadata differs')
  files[name]=json.loads(p.read_text())
queues=[]
live=[]
for p in (job/'framework-v2-performance/reports').glob('live-*.json'):
 if p.is_symlink() or p.stat().st_uid!=os.getuid() or p.stat().st_size>256*1024:raise ValueError('Own live report differs')
 live.append(json.loads(p.read_text()))
for p in (job/'framework-v2-performance/work').glob('*/job/v2-outbox.json'):
 if p.is_symlink() or p.stat().st_uid!=os.getuid() or p.stat().st_size>2*1024**2:raise ValueError('Own replay queue envelope differs')
 data=json.loads(p.read_text());pending=[r for r in data['rows'] if r['ack'] is None]
 queues.append({'path':str(p.relative_to(job)),'pending_objects':len(pending),
  'pending_bytes':sum(r['bytes'] for r in pending),'oldest_age_seconds':max((time.time()-r['queued_unix'] for r in pending),default=0),'total_objects':len(data['rows'])})
tail='';p=job/'logs/payload.log'
if p.exists():
 with p.open('rb') as f:f.seek(max(0,p.stat().st_size-5000));tail=f.read(5000).decode(errors='replace')
print(json.dumps({'at_unix':time.time(),'read_only':True,'run_id':l['run_id'],'terminal':systemd_job.terminal(props),
 'identity':l['identity'],'service_properties':props,'files':files,'replay_archive_queues':queues,'live_replay':live,'payload_tail':tail}))
'''
started=time.monotonic();r=subprocess.run(ssh_command(c),input=code,capture_output=True,text=True,encoding='utf-8',timeout=35)
if r.returncode:raise RuntimeError(r.stderr[-1200:])
value=json.loads(r.stdout);folder=run/'controller-observations';folder.mkdir(exist_ok=True)
from ptcg_lab.archive_ack import archive_root
receiver=archive_root(run/'online-archive')/run.name/'objects'
inflight=[dict(compressed_bytes=p.stat().st_size,seconds_since_last_write=time.time()-p.stat().st_mtime)
    for p in receiver.rglob('.incoming-gzip-*') if p.is_file()]
value['local_receiver_inflight']=inflight
dest=folder/(utcnow().replace(':','').replace('.','')+'.json');atomic_json(dest,value)
print(json.dumps({'run_id':run_id,'terminal':value['terminal'],'service':{k:v for k,v in value['service_properties'].items() if k in ['ActiveState','SubState','Result','ExecMainStatus','MemoryPeak','CPUUsageNSec','ControlGroup']},
    'progress':value['files'].get('framework-v2-progress.json'),'failure':value['files'].get('failure.json'),
    'replay_archive_queues':value.get('replay_archive_queues'),
    'live_replay':value.get('live_replay'),
    'local_receiver_inflight':value.get('local_receiver_inflight'),
    'warm_complete':value['files'].get('framework-v2-performance-warm.json',value['files'].get('framework-v2-result.json',{})).get('complete'),
    'cold_complete':value['files'].get('framework-v2-performance-cold.json',value['files'].get('framework-v2-fresh-result.json',{})).get('passed',value['files'].get('framework-v2-fresh-result.json',{}).get('complete')),
    'payload_error_tail':value['payload_tail'][-1400:] if value['terminal'] else None,'observation_seconds':time.monotonic()-started}))
