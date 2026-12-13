"""Exact failed-initialization and live free-space evidence, without a writer."""
from pathlib import Path
import json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,utcnow,sha256
from ptcg_lab.server_boundary_audit import ssh_command

def main():
    began=time.monotonic();run=ROOT/'runs/20261110T072338Z_pb1-main-bc-science-001_128771'
    out=run/'READONLY_START_FAILURE_002.json'
    if out.exists():raise FileExistsError('Immutable observed evidence')
    config=read_json(run/'config.json');manifest=read_json(run/'remote-training-manifest.json')
    expected=sum(x['bytes'] for x in manifest['files'])+manifest['reserved_future_bytes']
    remote=r'''import os,json,shutil,subprocess,signal
from pathlib import Path
signal.alarm(25)
root=Path('/srv/storage2/project_user/ptcg-hybrid-v3');job=root/'jobs/20261110T072338Z_pb1-main-bc-science-001_128771'
assert root.resolve()==root and job.resolve()==job and root.stat().st_uid==job.stat().st_uid==os.getuid()==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(root)}
unit='ptcg-hybrid-trial-128771-146.service'
p=subprocess.run(['systemctl','--user','show',unit,'--property=Id,LoadState,ActiveState,SubState,MainPID,ControlGroup,InvocationID,ExecMainStatus'],text=True,capture_output=True,timeout=10)
props=dict(line.split('=',1) for line in p.stdout.splitlines() if '=' in line)
assert props.get('LoadState')=='not-found' and props.get('MainPID')=='0' and not props.get('ControlGroup')
assert not (job/'checkpoint.pt').exists() and not (job/'metrics.json').exists() and not (job/'progress.json').exists()
stage=job/'stage';assert not stage.exists() or not list(stage.iterdir())
free=shutil.disk_usage(root).free
def logical(folder):
 total=0
 for directory,dirs,files in os.walk(folder,followlinks=False):
  for name in files+dirs:
   path=Path(directory)/name
   try:
    if path.is_symlink() or path.is_file():total+=path.lstat().st_size
   except FileNotFoundError:pass
 return total
old=Path('/srv/storage1/project_user/ptcg-hybrid-v3')
assert old.resolve()==old and old.stat().st_uid==os.getuid()
used=logical(root)+logical(old)+256*2**20
print(json.dumps({'at_server_unix':__import__('time').time(),'root':str(root),'uid':os.getuid(),'physical_free_bytes':free,
    'required_full_initial_admission_growth_bytes':GROWTH,'minimum_physical_free_reserve_bytes':20*2**30,
    'workspace_bytes_with_original256MiB_headroom':used,'phase_hard_max_bytes':271213448550,
    'admission_with_original_full_forecast_possible_now':free-GROWTH>=20*2**30 and used+GROWTH<=271213448550,'exact_failed_unit':unit,'unit_state':props,
    'GPU_service_never_started':True,'zero_uploaded_training_blobs':True,'zero_samples_and_optimizer_steps':True,
    'preserved_partial_initialization_files':[p.name for p in job.iterdir()],'read_only_no_server_write':True}))
'''.replace('GROWTH',str(expected))
    response=subprocess.run(ssh_command(config),input=remote,text=True,capture_output=True,timeout=35)
    value={'at':utcnow(),'CPU_seconds':time.monotonic()-began,'source_run_id':run.name,'read_only_no_server_write':True}
    if response.returncode:
        atomic_json(out,{**value,'complete':False,'error':response.stderr[-1800:]});raise RuntimeError('Finite read failed; preserve receipt')
    value.update(json.loads(response.stdout),complete=True,script_sha256=sha256(__file__))
    atomic_json(out,value);print(value)
if __name__=='__main__':main()
