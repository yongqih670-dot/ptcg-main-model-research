"""Read-only PB1 ownership/mount/space/GPU inspection; never starts a service."""
from pathlib import Path
import argparse
import json
import subprocess
import sys
import time
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import read_json, atomic_json, utcnow, sha256
from ptcg_lab.server_boundary_audit import ssh_command

REMOTE = r'''import json,os,shutil,subprocess
from pathlib import Path
roots=[Path('/srv/storage2/project_user/ptcg-hybrid-v3'),Path('/srv/storage1/project_user/ptcg-hybrid-v3')]
def run(args):
 p=subprocess.run(args,text=True,capture_output=True,timeout=20,check=True)
 return p.stdout.strip()
observed=[]
for root in roots:
 st=root.lstat()
 assert root.resolve()==root and not root.is_symlink() and st.st_uid==os.getuid()==1005
 assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(root)}
 size=int(run(['du','--apparent-size','--count-links','--summarize','--block-size=1',str(root)]).split()[0])
 observed.append({'root':str(root),'uid':st.st_uid,'device':st.st_dev,'inode':st.st_ino,'mode':oct(st.st_mode&0o777),'logical_apparent_bytes_conservative':size,'physical_free_bytes':shutil.disk_usage(root).free})
units=run(['systemctl','--user','list-units','--all','--plain','--no-pager','--no-legend','ptcg-hybrid-trial-*']).splitlines()
names=[line.split()[0] for line in units]
properties=run(['systemctl','--user','show',*names,'--property=Id,MainPID,ControlGroup,ActiveState,SubState,Result,ExecMainStatus,InvocationID']) if names else ''
services=[]
for block in properties.split('\n\n'):
 row=dict(line.split('=',1) for line in block.splitlines() if '=' in line)
 if not row:continue
 group=row.get('ControlGroup','');path=Path('/sys/fs/cgroup'+group)/'cgroup.procs'
 row['observed_cgroup_PIDs']=path.read_text().split() if group and path.exists() else []
 services.append(row)
live=[r for r in services if int(r.get('MainPID','0')) or r['observed_cgroup_PIDs'] or r.get('ActiveState') in ('activating','deactivating')]
print(json.dumps({'roots':observed,'combined_project_bytes':sum(r['logical_apparent_bytes_conservative'] for r in observed),'mounts':[line for line in Path('/proc/self/mountinfo').read_text().splitlines() if '/srv/storage2 ' in line or '/srv/storage1 ' in line],'owned_project_service_count':len(services),'owned_project_service_identity_and_cgroup':services,'live_owned_project_services':live,'remain_after_exit_active_exited_units_are_not_live_processes':True,'GPU_4_7':run(['nvidia-smi','--id=4,5,6,7','--query-gpu=index,uuid,memory.used,memory.free,memory.total,utilization.gpu','--format=csv,noheader,nounits']).splitlines(),'compute_memory_only':run(['nvidia-smi','--query-compute-apps=gpu_uuid,pid,used_gpu_memory','--format=csv,noheader,nounits']).splitlines(),'read_only_no_server_write':True}))
'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError('Read-only observations are immutable')
    config = read_json(ROOT/'research/autonomy/activations/NT1-TR17B-tactical-20261109/configs/nt1-d0-native-cut-006-reused-inputs.json')
    started = time.monotonic()
    response = subprocess.run(ssh_command(config), input=REMOTE, text=True, capture_output=True, timeout=90)
    if response.returncode:
        atomic_json(args.output, {'at': utcnow(), 'complete': False, 'returncode': response.returncode,
            'CPU_seconds': time.monotonic()-started, 'stderr': response.stderr[-2000:], 'read_only_no_server_write': True})
        raise RuntimeError('Read-only server probe failed; no remote writer was started')
    value = json.loads(response.stdout)
    value.update(at=utcnow(), complete=True, CPU_seconds=time.monotonic()-started,
                 accounting_pending_until_active_data_job_closes=True, source_sha256=sha256(__file__))
    atomic_json(args.output, value)
    print({k: value[k] for k in ['combined_project_bytes', 'GPU_4_7', 'live_owned_project_services', 'CPU_seconds']})


if __name__ == '__main__':
    main()
