"""Read-only positive zero-update and actual Linux corrected-path verification."""
import copy
import json
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.continuous_mainline import normalize_fixed_file_paths

rid='20261027T151831Z_tr11-fixed-opponent-3CPU-basic-learning_a4c4b7';run=ROOT/'runs'/rid
config=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
original=read_json(ROOT/config['training_config_template']);normalized=normalize_fixed_file_paths(copy.deepcopy(original))
rows=[{'path':f['path']+'/'+name,'sha256':digest} for f in normalized['league']['fixed_opponents'] for name,digest in f['files'].items()]
params={'root':config['server_project_root'],'run_id':rid,'identity':lease['identity'],
    'manifest_sha256':sha256(run/'remote-training-manifest.json'),'source_hashes':read_json(run/'remote-source.json'),
    'checkpoint_sha256':config['existing_restore_source']['checkpoint_reference']['sha256'],'corrected_paths':rows}
code='P='+repr(params)+r'''
import os,pathlib,hashlib,json,sys,time
root=pathlib.Path(P['root']);job=root/'jobs'/P['run_id'];uid=os.getuid()
assert str(root)=='/srv/storage2/project_user/ptcg-hybrid-v3'
def owned(path):
 path=pathlib.Path(path)
 assert path.resolve()==path and (path==root or root in path.parents)
 current=path
 while current!=root.parent:
  assert not current.is_symlink() and current.stat().st_uid==uid
  if current==root:break
  current=current.parent
 return path
for path in [root,root/'jobs',job,job/'control/ptcg_lab/systemd_job.py']:owned(path)
assert hashlib.sha256((job/'training-manifest.raw.json').read_bytes()).hexdigest()==P['manifest_sha256']
assert json.loads((job/'identity.json').read_text())==P['identity']
assert hashlib.sha256((job/'control/ptcg_lab/systemd_job.py').read_bytes()).hexdigest()==P['source_hashes']['ptcg_lab/systemd_job.py']
sys.path.insert(0,str(job/'control'))
from ptcg_lab import systemd_job
boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip();props=systemd_job.inspect_service(P['identity']['unit'])
assert systemd_job.identity(props,boot)==P['identity'] and systemd_job.terminal(props) and props['ControlGroup']==''
def digest(path):
 h=hashlib.sha256();size=0;start=time.monotonic()
 with owned(path).open('rb') as f:
  while block:=f.read(1024*1024):
   h.update(block);size+=len(block)
   delay=size/(16*2**20)-(time.monotonic()-start)
   if delay>0:time.sleep(delay)
 return h.hexdigest(),size
index=json.loads(owned(job/'checkpoint-commits/index.json').read_text());point=index['commits'][-1]
assert len(index['commits'])==1 and point['cursor']=={'version':5,'trained_decisions':35422,'next_series_id':222} and point['pending']==[]
cp_hash,cp_bytes=digest(job/point['checkpoint']['path']);assert cp_hash==P['checkpoint_sha256']==point['checkpoint']['sha256']
for name in ['series','rollouts']:
 path=job/name
 assert not path.exists() or not list(owned(path).iterdir())
assert not (job/'inflight.json').exists() and not (job/'training-updates.json').exists() and not (job/'model.pt').exists()
verified=[]
for row in P['corrected_paths']:
 value,size=digest(job/'control'/row['path']);assert value==row['sha256']
 verified.append({**row,'bytes':size})
print(json.dumps({'same_invocation_terminal':True,'service_properties':props,'parent_checkpoint_sha256':cp_hash,
 'parent_checkpoint_bytes':cp_bytes,'checkpoint_cursor':point['cursor'],'checkpoint_generations':len(index['commits']),
 'no_new_series_rollouts_inflight_updates_or_model':True,'new_games':0,'new_optimizer_steps':0,'new_actual_unique_PPO_decisions':0,
 'corrected_Linux_paths_full_SHA_verified':verified,'source_files_untouched':True,'GPU_or_training_used':False,'server_unix':time.time()}))
'''
actual=subprocess.run(ssh_command(config),input=code,text=True,capture_output=True,timeout=40)
if actual.returncode:raise RuntimeError('Exact read-only Linux path audit failed: '+actual.stderr[-600:])
record={'at':utcnow(),'read_only':True,'run_id':rid,'identity':lease['identity'],'repair_source_sha256':sha256(ROOT/'ptcg_lab/continuous_mainline.py'),**json.loads(actual.stdout)}
output=ROOT/'research/autonomy/engineering/TR11-zero-update-Linux-path-repair-audit-20261027.json'
assert not output.exists();atomic_json(output,record)
print({'new_actual_PPO_decisions':0,'new_games':0,'Linux_paths_verified':len(record['corrected_Linux_paths_full_SHA_verified']),
    'terminal_verified':True,'report':output.relative_to(ROOT).as_posix(),'sha256':sha256(output)})
