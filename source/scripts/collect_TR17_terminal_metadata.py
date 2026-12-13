"""Complete missing small terminal metadata without changing owned server state."""
import sys,subprocess,json,base64,hashlib
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
run=root/'runs'/sys.argv[1];config=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
if config.get('forward_phase')!='TR17' or run.name!=lease['run_id']:raise ValueError('TR17 exact owned source required')
manifest_sha=sha256(run/'remote-training-manifest.json');sources=read_json(run/'remote-source.json')
script="""import json,os,sys,hashlib,base64
from pathlib import Path
p=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/RUN
if p.resolve()!=p or p.stat().st_uid!=os.getuid():raise ValueError('Source owner differs')
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
if sha(p/'training-manifest.raw.json')!=MANIFEST or json.loads((p/'identity.json').read_bytes())!=IDENTITY:raise ValueError('Source manifest/identity differs')
for name,digest in SOURCES.items():
 if sha(p/'control'/name)!=digest:raise ValueError('Frozen original source changed')
sys.path.insert(0,str(p/'control'))
from ptcg_lab import systemd_job
props=systemd_job.inspect_service(IDENTITY['unit']);boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
if systemd_job.identity(props,boot)!=IDENTITY or not systemd_job.terminal(props) or props.get('ControlGroup'):raise ValueError('Exact source is not terminal and empty')
files={}
for name in ['recovery-v2.json','TR17-frozen-start-index.json','TR17-frozen-start.json','TR17-new-GPU-stream-origin.json',
 'latest-exact-GPU-restore.json','complete-inherited-state-restore.json','TR17-selfplay-snapshot-audit.json',
 'framework-v3-native-manifest.json','framework-v2-cadence.jsonl','framework-v2-cold-recovery.json',
 'TR17-real-input-parity.json','TR17-real-full-BPTT.json','TR17-native-adapter-comparison.json',
 'TR17-next-step-reference.json','TR17-cold-next-step-comparison.json',
 'derived-inheritance.json','payload-config.json','training-updates.json','league.json','progress.json','metrics.json','inflight.json','failure.json',
 'phase-timing-train.json','TR17-real-input-parity-failed.json']:
 q=p/name
 if q.exists():
  raw=q.read_bytes()
  if len(raw)>8*2**20:raise ValueError('Small metadata bound exceeded')
  files[name]={'sha256':hashlib.sha256(raw).hexdigest(),'base64':base64.b64encode(raw).decode()}
print(json.dumps({'identity':IDENTITY,'properties':props,'files':files}))
""".replace('RUN',repr(run.name)).replace('MANIFEST',repr(manifest_sha)).replace('IDENTITY',repr(lease['identity'])).replace('SOURCES',repr(sources))
result=subprocess.run(ssh_command(config)+['python3 -'],input=script,capture_output=True,text=True,encoding='utf-8',timeout=60)
if result.returncode:raise RuntimeError(result.stderr[:3000])
report=json.loads(result.stdout);output=run/'remote-results';output.mkdir(exist_ok=True)
for name,item in report['files'].items():
 raw=base64.b64decode(item['base64'],validate=True)
 if hashlib.sha256(raw).hexdigest()!=item['sha256']:raise ValueError('Metadata transport SHA differs')
 target=output/name
 if target.exists():
  if sha256(target)!=item['sha256']:raise ValueError('Original terminal metadata changed; never overwrite')
 else:
  with target.open('xb') as stream:stream.write(raw);stream.flush();__import__('os').fsync(stream.fileno())
 item.pop('base64')
atomic_json(run/'terminal-metadata-completed.json',{'at':utcnow(),'read_only_server':True,'report':report,
 'original_attempt_and_charges_not_rewritten':True,'fresh_GPU_recovery_still_required':not (output/'framework-v2-cold-recovery.json').exists()})
print({'complete':True,'metadata_files':len(report['files']),'remote_state_modified':False})
