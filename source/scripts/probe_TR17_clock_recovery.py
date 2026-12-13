"""Read-only source/resource probe, plus a tiny anonymous-memory capability test."""
import sys,json,subprocess
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,utcnow,sha256
from ptcg_lab.server_boundary_audit import ssh_command
RID='20261104T180235Z_tr17-a-science-002_fe33c2';run=root/'runs'/RID
dest=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104/science-a002-recovery-20261105';dest.mkdir(exist_ok=True)
config=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
script="""import json,os,sys,shutil,hashlib,fcntl,subprocess
from pathlib import Path
r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');p=r/'jobs'/RUN
if p.resolve()!=p or p.stat().st_uid!=os.getuid():raise ValueError('Exact private source required')
if json.loads((p/'identity.json').read_bytes())!=IDENTITY:raise ValueError('Original source identity changed')
sys.path.insert(0,str(p/'control'))
from ptcg_lab import systemd_job
props=systemd_job.inspect_service(IDENTITY['unit']);boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
if systemd_job.identity(props,boot)!=IDENTITY or not systemd_job.terminal(props) or props.get('ControlGroup'):raise ValueError('Original service not terminal/empty')
index=json.loads((p/'recovery-v2.json').read_bytes());point=index['points'][-1]
inflight=json.loads((p/'inflight.json').read_bytes());cursor=point['cursor']['next_series_id']
tail=[q.name for q in (p/'series').glob('[0-9]'*6+'.json') if int(q.stem)>=cursor]
if tail:raise ValueError('Unexpected complete postcheckpoint BO3 must be preserved first')
fd=os.memfd_create('ptcg-clock-capability',os.MFD_CLOEXEC|os.MFD_ALLOW_SEALING)
try:
 os.ftruncate(fd,16440);os.pwrite(fd,b'owned-volatile-clock',0)
 fcntl.fcntl(fd,fcntl.F_ADD_SEALS,fcntl.F_SEAL_GROW|fcntl.F_SEAL_SHRINK|fcntl.F_SEAL_SEAL)
 assert os.pread(fd,20,0)==b'owned-volatile-clock'
 mem={'memfd':True,'fixed_size_seals':True,'pread_pwrite':True,'anonymous_no_filesystem_path':True}
finally:os.close(fd)
gpu=subprocess.run(['nvidia-smi','--query-gpu=index,memory.free,memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=10).stdout
from ptcg_lab.server_workspace import logical_bytes
print(json.dumps({'terminal_identity':IDENTITY,'terminal_properties':props,'latest_point_generation':point['generation'],
 'index_sha256':hashlib.sha256((p/'recovery-v2.json').read_bytes()).hexdigest(),'inflight':inflight,
 'inflight_sha256':hashlib.sha256((p/'inflight.json').read_bytes()).hexdigest(),'complete_postcheckpoint_BO3':tail,
 'memfd_capability':mem,'server_owned_root_bytes':logical_bytes(r),'physical_free_bytes':shutil.disk_usage(r).free,
 'GPU_rows':[line for line in gpu.splitlines() if int(line.split(',')[0]) in (4,5,6,7)]}))
""".replace('RUN',repr(RID)).replace('IDENTITY',repr(lease['identity']))
result=subprocess.run(ssh_command(config)+['python3 -'],input=script,capture_output=True,text=True,encoding='utf8',timeout=90)
if result.returncode:raise RuntimeError(result.stderr[:3000])
report={'at':utcnow(),**json.loads(result.stdout),'no_training_service_started_or_signaled':True,'server_files_changed':False}
atomic_json(dest/'READONLY_RECOVERY_AND_CAPABILITY.json',report)
print(json.dumps({k:report[k] for k in ['latest_point_generation','complete_postcheckpoint_BO3','memfd_capability','physical_free_bytes','GPU_rows']},ensure_ascii=False))
