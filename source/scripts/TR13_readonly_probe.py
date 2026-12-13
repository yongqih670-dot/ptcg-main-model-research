import json
import subprocess
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.server_boundary_audit import ssh_command

REMOTE=r'''
import json,os,subprocess,shutil
from pathlib import Path
root=Path('/srv/storage2/project_user/ptcg-hybrid-v3')
assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(root)}
def run(args):return subprocess.run(args,capture_output=True,text=True,check=True,timeout=30).stdout.strip()
roots=[root,Path('/srv/storage1/project_user/ptcg-hybrid-v3')]
sizes={str(p):sum((Path(d)/n).lstat().st_size for d,_,files in os.walk(p,followlinks=False) for n in files) for p in roots}
result={'uid':os.getuid(),'realpaths':{str(p):str(p.resolve()) for p in roots},'project_logical_bytes':sizes,
        'physical_free_bytes':{str(p):shutil.disk_usage(p).free for p in roots},
        'GPU':run(['nvidia-smi','--query-gpu=index,uuid,memory.used,memory.free,memory.total,utilization.gpu','--format=csv,noheader,nounits']).splitlines(),
        'compute':run(['nvidia-smi','--query-compute-apps=gpu_uuid,pid,used_gpu_memory','--format=csv,noheader,nounits']).splitlines(),
        'logical_CPU':os.cpu_count(),'affinity_CPU':len(os.sched_getaffinity(0)),
        'memory':{x.split(':')[0]:x.split(':')[1].strip() for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith(('MemTotal:','MemAvailable:'))},
        'loadavg':list(os.getloadavg())}
print(json.dumps(result))
'''

def main():
    config=read_json(ROOT/'runs/20261029T033514Z_tr12-early-stop-zero-update-GPU_f6e903/config.json')
    result=subprocess.run(ssh_command(config)+['python3 -'],input=REMOTE,text=True,capture_output=True,check=True,timeout=120)
    value=json.loads(result.stdout);value['at']=utcnow()
    path=ROOT/'research/autonomy/activations/TR13-volume-100000-20261030/readonly-resource-probe.json'
    atomic_json(path,value)
    print(json.dumps({'at':value['at'],'GPU_4_7':value['GPU'][4:8],
        'compute_GPU_UUIDs':sorted({x.split(',')[0].strip() for x in value['compute']}),
        'server_total_GiB':sum(value['project_logical_bytes'].values())/2**30,
        'server_HDD2_free_GiB':value['physical_free_bytes'][config['server_project_root']]/2**30}))

if __name__=='__main__':main()
