"""Read-only private non-job storage summary and actual filesystem kind."""
from pathlib import Path
import json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
def main():
    began=time.monotonic();sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
    if s.get('active_job') or s.get('active_run_id'):raise ValueError('Idle sole controller only')
    out=ROOT/'research/autonomy/activations/PB1-public-replay-20261109/immutable-input-physical-dedup-20261110/READONLY_ENGINEERING_STORAGE.json'
    if out.exists():raise FileExistsError('Immutable observation')
    remote=r'''import json,os,subprocess,shutil,signal
from pathlib import Path
signal.alarm(40)
root=Path('/srv/storage2/project_user/ptcg-hybrid-v3')
assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(root)}
dirs=[str(root/'engineering'),str(root/'tmp')]
p=subprocess.run(['du','-x','--block-size=1','--max-depth=2',*dirs],text=True,capture_output=True,timeout=30,check=True)
print(json.dumps({'private_non_job_directory_allocations':p.stdout.splitlines(),'filesystem_mountinfo':[line for line in Path('/proc/self/mountinfo').read_text().splitlines() if '/srv/storage2 ' in line],
    'physical_free_bytes':shutil.disk_usage(root).free,'read_only_no_server_mutations':True}))
'''
    attempts=[]
    for index in range(3):
        r=subprocess.run(ssh_command(read_json(ROOT/'configs/pb1-main-bc-science-001.json')),input=remote,text=True,capture_output=True,timeout=45)
        attempts.append({'readonly_connection':index+1,'exit_code':r.returncode,'stderr':r.stderr[-400:]})
        if not r.returncode:break
        if index<2:time.sleep(2)
    cost=time.monotonic()-began+2;d={'at':utcnow(),'complete':r.returncode==0,'CPU_seconds':cost,'new_raw':0,'source_sha256':sha256(__file__)}
    d.update(json.loads(r.stdout) if r.returncode==0 else {'error':r.stderr[-1600:]});d['readonly_connection_attempts']=attempts
    atomic_json(out,d);s=read_json(sp);ph=s['forward_phases']['PB1'];s['budget_used']['cpu_job_wall_hours']+=cost/3600
    ph['CPU_seconds_charged']=(s['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
    ph['support_CPU_receipts'].append({'path':out.relative_to(ROOT).as_posix(),'sha256':sha256(out)});atomic_json(sp,s)
    print(d)
    if r.returncode:raise SystemExit(1)
if __name__=='__main__':main()
