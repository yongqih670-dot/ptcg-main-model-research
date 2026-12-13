"""Read-only actual ownership, space and authorized GPU capacity before activation."""
from pathlib import Path
import ast,json,os,shutil,stat,subprocess,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
D=ROOT/'research/autonomy/activations/TR15-selfplay-100000-20261101'
remote='''import json,os,shutil,subprocess
from pathlib import Path
r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');old=Path('/srv/storage1/project_user/ptcg-hybrid-v3')
assert r.resolve()==r and r.stat().st_uid==os.getuid()==1005
assert json.loads((r/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(r)}
sizes={str(p):sum((Path(d)/n).lstat().st_size for d,_,names in os.walk(p,followlinks=False) for n in names) for p in [r,old]}
def run(a):return subprocess.run(a,capture_output=True,text=True,check=True,timeout=15).stdout.strip().splitlines()
print(json.dumps({'root':str(r),'uid':os.getuid(),'project_logical_bytes':sizes,'physical_free_bytes':shutil.disk_usage(r).free,
 'GPU':run(['nvidia-smi','--query-gpu=index,uuid,memory.used,memory.free,memory.total,utilization.gpu','--format=csv,noheader,nounits']),
 'compute':run(['nvidia-smi','--query-compute-apps=gpu_uuid,pid,used_gpu_memory','--format=csv,noheader,nounits'])}))
'''
cfg=read_json(ROOT/'runs/20261030T142634Z_tr13-volume-segment-004_53eca8/config.json')
out=subprocess.run(ssh_command(cfg),input=remote,text=True,capture_output=True,check=True,timeout=60)
tree=ast.parse((ROOT/'scripts/run_experiment.py').read_text(encoding='utf-8-sig'));fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='artifact_gib')
space={'ROOT':ROOT,'os':os,'stat':stat,'Path':Path};exec(compile(ast.Module(body=[fn],type_ignores=[]),'actual_artifact_scan','exec'),space)
local=space['artifact_gib']();free=shutil.disk_usage(ROOT).free/2**30
value={'at':utcnow(),'local_realpath':str(ROOT.resolve()),'local_project_GiB':local,'local_physical_free_GiB':free,'server':json.loads(out.stdout)}
assert ROOT.resolve()==Path('D:/project') and local+12<200 and free-12>=20
value['server_fits_engineering_plus_science_forecast_18GiB']=sum(value['server']['project_logical_bytes'].values())+18*2**30<80*2**30 and value['server']['physical_free_bytes']-18*2**30>=20*2**30
atomic_json(D/'readonly-capacity.json',value)
print({'local_GiB':local,'free_GiB':free,'server_GiB':sum(value['server']['project_logical_bytes'].values())/2**30,'GPU_4_7':value['server']['GPU'][4:8]})
